import React, { useEffect, useRef, useState } from 'react';
import * as THREE from 'three';
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js';
import { Sparkles, Eye, RotateCcw, Camera } from 'lucide-react';
import { Project } from '../types';

interface Model3DTabProps {
  project: Project;
}

export const Model3DTab: React.FC<Model3DTabProps> = ({ project }) => {
  const containerRef = useRef<HTMLDivElement>(null);
  const [viewMode, setViewMode] = useState<'furnished' | 'structural'>('furnished');
  const [cameraPreset, setCameraPreset] = useState<'perspective' | 'top' | 'front'>('perspective');

  const sceneRef = useRef<THREE.Scene | null>(null);
  const cameraRef = useRef<THREE.PerspectiveCamera | null>(null);
  const rendererRef = useRef<THREE.WebGLRenderer | null>(null);
  const controlsRef = useRef<OrbitControls | null>(null);

  useEffect(() => {
    if (!containerRef.current) return;

    // 1. Scene setup
    const scene = new THREE.Scene();
    scene.background = new THREE.Color(0xf1f5f9);
    sceneRef.current = scene;

    const width = containerRef.current.clientWidth;
    const height = containerRef.current.clientHeight || 550;

    // 2. Camera setup
    const camera = new THREE.PerspectiveCamera(50, width / height, 0.1, 1000);
    camera.position.set(15, 12, 20);
    cameraRef.current = camera;

    // 3. Renderer setup
    const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
    renderer.setSize(width, height);
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    renderer.shadowMap.enabled = true;
    containerRef.current.appendChild(renderer.domElement);
    rendererRef.current = renderer;

    // 4. Controls
    const controls = new OrbitControls(camera, renderer.domElement);
    controls.enableDamping = true;
    controls.dampingFactor = 0.05;
    controls.target.set(
      project.settings.buildingLength / 2,
      1.0,
      project.settings.buildingWidth / 2
    );
    controlsRef.current = controls;

    // 5. Lighting
    const ambientLight = new THREE.AmbientLight(0xffffff, 0.7);
    scene.add(ambientLight);

    const dirLight = new THREE.DirectionalLight(0xffffff, 0.8);
    dirLight.position.set(20, 30, 20);
    dirLight.castShadow = true;
    scene.add(dirLight);

    const gridHelper = new THREE.GridHelper(50, 50, 0x94a3b8, 0xccbdc1);
    gridHelper.position.set(project.settings.buildingLength / 2, 0, project.settings.buildingWidth / 2);
    scene.add(gridHelper);

    // 6. Build 3D Geometry from Project
    const { rooms, furniture } = project;

    // Floor base
    const floorGeo = new THREE.PlaneGeometry(project.settings.buildingLength, project.settings.buildingWidth);
    const floorMat = new THREE.MeshStandardMaterial({ color: 0xe2e8f0, roughness: 0.8 });
    const floorMesh = new THREE.Mesh(floorGeo, floorMat);
    floorMesh.rotation.x = -Math.PI / 2;
    floorMesh.position.set(project.settings.buildingLength / 2, 0, project.settings.buildingWidth / 2);
    scene.add(floorMesh);

    // Rooms (Floors & Walls)
    rooms.forEach((room) => {
      const rx = room.x + room.length / 2;
      const rz = room.y + room.width / 2;

      // Room Floor Plate
      const rFloorGeo = new THREE.BoxGeometry(room.length, 0.05, room.width);
      const rFloorMat = new THREE.MeshStandardMaterial({ 
        color: room.color ? new THREE.Color(room.color) : 0xffffff,
        roughness: 0.5 
      });
      const rFloor = new THREE.Mesh(rFloorGeo, rFloorMat);
      rFloor.position.set(rx, 0.025, rz);
      scene.add(rFloor);

      // Walls perimeter boxes
      const wallMat = new THREE.MeshStandardMaterial({ color: 0xf8fafc, roughness: 0.3 });
      const wallHeight = room.height;
      const th = 0.15; // wall thickness

      // North wall
      const nWall = new THREE.Mesh(new THREE.BoxGeometry(room.length, wallHeight, th), wallMat);
      nWall.position.set(rx, wallHeight / 2, room.y + th / 2);
      scene.add(nWall);

      // South wall
      const sWall = new THREE.Mesh(new THREE.BoxGeometry(room.length, wallHeight, th), wallMat);
      sWall.position.set(rx, wallHeight / 2, room.y + room.width - th / 2);
      scene.add(sWall);

      // West wall
      const wWall = new THREE.Mesh(new THREE.BoxGeometry(th, wallHeight, room.width), wallMat);
      wWall.position.set(room.x + th / 2, wallHeight / 2, rz);
      scene.add(wWall);

      // East wall
      const eWall = new THREE.Mesh(new THREE.BoxGeometry(th, wallHeight, room.width), wallMat);
      eWall.position.set(room.x + room.length - th / 2, wallHeight / 2, rz);
      scene.add(eWall);
    });

    // Furniture (if furnished mode)
    if (viewMode === 'furnished') {
      furniture.forEach((furn) => {
        const parentRoom = rooms.find(r => r.id === furn.roomId);
        if (!parentRoom) return;

        const fx = parentRoom.x + furn.x + furn.width / 2;
        const fz = parentRoom.y + furn.y + furn.depth / 2;
        const fy = furn.height / 2;

        const furnGeo = new THREE.BoxGeometry(furn.width, furn.height, furn.depth);
        const furnMat = new THREE.MeshStandardMaterial({ 
          color: furn.category === 'Living' ? 0x3b82f6 : furn.category === 'Kitchen' ? 0x10b981 : 0x8b5cf6,
          roughness: 0.4 
        });
        const furnMesh = new THREE.Mesh(furnGeo, furnMat);
        furnMesh.position.set(fx, fy, fz);
        furnMesh.rotation.y = THREE.MathUtils.degToRad(furn.rotation);
        scene.add(furnMesh);
      });
    }

    // Animation Loop
    let animationFrameId: number;
    const animate = () => {
      animationFrameId = requestAnimationFrame(animate);
      controls.update();
      renderer.render(scene, camera);
    };
    animate();

    const handleResize = () => {
      if (!containerRef.current || !renderer || !camera) return;
      const w = containerRef.current.clientWidth;
      const h = containerRef.current.clientHeight || 550;
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
      renderer.setSize(w, h);
    };
    window.addEventListener('resize', handleResize);

    return () => {
      window.removeEventListener('resize', handleResize);
      cancelAnimationFrame(animationFrameId);
      renderer.dispose();
      if (containerRef.current && renderer.domElement) {
        containerRef.current.removeChild(renderer.domElement);
      }
    };
  }, [project, viewMode]);

  const handleCameraChange = (preset: 'perspective' | 'top' | 'front') => {
    setCameraPreset(preset);
    if (!cameraRef.current || !controlsRef.current) return;
    const cx = project.settings.buildingLength / 2;
    const cz = project.settings.buildingWidth / 2;

    if (preset === 'top') {
      cameraRef.current.position.set(cx, 25, cz + 0.1);
      controlsRef.current.target.set(cx, 0, cz);
    } else if (preset === 'front') {
      cameraRef.current.position.set(cx, 5, cz + 20);
      controlsRef.current.target.set(cx, 1.5, cz);
    } else {
      cameraRef.current.position.set(15, 12, 20);
      controlsRef.current.target.set(cx, 1.0, cz);
    }
  };

  return (
    <div className="max-w-7xl mx-auto p-6 space-y-6">
      
      {/* Header Banner */}
      <div className="bg-gradient-to-r from-slate-900 via-indigo-950 to-blue-950 p-6 rounded-2xl text-white shadow-xl flex flex-wrap justify-between items-center gap-4 border border-slate-800">
        <div>
          <h2 className="text-xl font-bold flex items-center space-x-2">
            <Sparkles className="w-6 h-6 text-blue-400" />
            <span>Interactive 3D Architectural Visualization</span>
          </h2>
          <p className="text-sm text-slate-300 mt-1">
            Navigate your home model in 3D with realistic lighting, materials, and camera presets.
          </p>
        </div>

        {/* Controls */}
        <div className="flex flex-wrap items-center gap-3">
          <div className="flex items-center space-x-1 bg-slate-800 p-1 rounded-xl border border-slate-700">
            <button
              onClick={() => setViewMode('furnished')}
              className={`px-3 py-1.5 rounded-lg text-xs font-medium transition-all ${
                viewMode === 'furnished' ? 'bg-blue-600 text-white' : 'text-slate-300 hover:text-white'
              }`}
            >
              Furnished View
            </button>
            <button
              onClick={() => setViewMode('structural')}
              className={`px-3 py-1.5 rounded-lg text-xs font-medium transition-all ${
                viewMode === 'structural' ? 'bg-blue-600 text-white' : 'text-slate-300 hover:text-white'
              }`}
            >
              Structural Shell
            </button>
          </div>

          <div className="flex items-center space-x-1 bg-slate-800 p-1 rounded-xl border border-slate-700">
            <button
              onClick={() => handleCameraChange('perspective')}
              className={`px-3 py-1.5 rounded-lg text-xs font-medium ${cameraPreset === 'perspective' ? 'bg-indigo-600 text-white' : 'text-slate-300 hover:text-white'}`}
            >
              Perspective
            </button>
            <button
              onClick={() => handleCameraChange('top')}
              className={`px-3 py-1.5 rounded-lg text-xs font-medium ${cameraPreset === 'top' ? 'bg-indigo-600 text-white' : 'text-slate-300 hover:text-white'}`}
            >
              Top Plan
            </button>
            <button
              onClick={() => handleCameraChange('front')}
              className={`px-3 py-1.5 rounded-lg text-xs font-medium ${cameraPreset === 'front' ? 'bg-indigo-600 text-white' : 'text-slate-300 hover:text-white'}`}
            >
              Front Elevation
            </button>
          </div>
        </div>
      </div>

      {/* 3D Canvas Viewport */}
      <div 
        ref={containerRef} 
        className="w-full h-[600px] rounded-2xl shadow-2xl border border-slate-300 overflow-hidden relative bg-slate-100"
      >
        <div className="absolute bottom-4 left-4 bg-slate-900/80 backdrop-blur text-white px-3 py-2 rounded-xl text-xs font-medium shadow pointer-events-none">
          Left Click + Drag to Orbit | Scroll to Zoom | Right Click + Drag to Pan
        </div>
      </div>

    </div>
  );
};
