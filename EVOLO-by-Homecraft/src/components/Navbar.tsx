import React, { useRef, useState } from 'react';
import { 
  Building2, 
  FolderOpen, 
  Save, 
  Download, 
  Sparkles, 
  Compass, 
  Layers, 
  Maximize2,
  FileText,
  RotateCcw,
  Calculator
} from 'lucide-react';
import { Project, UnitSystem } from '../types';
import { SAMPLE_PROJECTS } from '../sampleProjects';

interface NavbarProps {
  project: Project;
  setProject: React.Dispatch<React.SetStateAction<Project>>;
  activeTab: string;
  setActiveTab: (tab: string) => void;
  onOpenAIModal: () => void;
}

export const Navbar: React.FC<NavbarProps> = ({
  project,
  setProject,
  activeTab,
  setActiveTab,
  onOpenAIModal
}) => {
  const [showLoadMenu, setShowLoadMenu] = useState(false);
  const [showExportMenu, setShowExportMenu] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const handleImportJSON = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = '';
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      try {
        const data = JSON.parse(String(reader.result));
        if (!data?.settings?.name || !Array.isArray(data.rooms) || !Array.isArray(data.openings) || !Array.isArray(data.furniture)) {
          throw new Error('Missing settings, rooms, openings or furniture');
        }
        setProject(data as Project);
        setShowLoadMenu(false);
      } catch (err: any) {
        alert('Could not open this file. It is not a valid EVOLO project (.json).\n' + (err?.message || ''));
      }
    };
    reader.readAsText(file);
  };

  const handlePrint = () => {
    setActiveTab('plan2d');
    setTimeout(() => window.print(), 300);
  };

  const handleUnitToggle = () => {
    const newUnit: UnitSystem = project.settings.unitSystem === 'metric' ? 'imperial' : 'metric';
    setProject(prev => ({
      ...prev,
      updatedAt: new Date().toISOString(),
      settings: { ...prev.settings, unitSystem: newUnit }
    }));
  };

  const handleSaveJSON = () => {
    const dataStr = "data:text/json;charset=utf-8," + encodeURIComponent(JSON.stringify(project, null, 2));
    const downloadAnchor = document.createElement('a');
    downloadAnchor.setAttribute("href", dataStr);
    downloadAnchor.setAttribute("download", `${project.settings.name.toLowerCase().replace(/\s+/g, '-')}-evolo.json`);
    document.body.appendChild(downloadAnchor);
    downloadAnchor.click();
    downloadAnchor.remove();
  };

  const handleLoadSample = (sample: Project) => {
    setProject(sample);
    setShowLoadMenu(false);
  };

  const handleNewProject = () => {
    if (window.confirm("Create a new empty project? Any unsaved changes will be lost.")) {
      setProject({
        id: `proj-${Date.now()}`,
        createdAt: new Date().toISOString(),
        updatedAt: new Date().toISOString(),
        settings: {
          name: 'My New Dream Home',
          address: '123 Architectural Way',
          notes: 'Created with EVOLO-By Homecraft',
          unitSystem: 'metric',
          buildingLength: 12.0,
          buildingWidth: 10.0,
          floorsCount: 1,
          floors: [{ index: 0, name: 'Ground Floor', height: 3.0 }],
          exteriorWallThickness: 0.25,
          interiorWallThickness: 0.12,
          northAngle: 0,
          scale: '1:100',
        },
        rooms: [
          {
            id: 'r-1',
            name: 'Living Room',
            type: 'Living room',
            floorIndex: 0,
            length: 5.0,
            width: 4.0,
            height: 3.0,
            x: 0.5,
            y: 0.5,
            wallFinish: 'White Paint',
            floorFinish: 'Wood Tile',
            ceilingFinish: 'Standard White',
            color: '#fef3c7'
          }
        ],
        openings: [],
        furniture: []
      });
    }
  };

  return (
    <header className="bg-slate-900 text-white border-b border-slate-800 sticky top-0 z-50 shadow-md">
      <div className="max-w-7xl mx-auto px-4 py-3 flex flex-wrap items-center justify-between gap-4">
        
        {/* Brand & Title */}
        <div className="flex items-center space-x-3">
          <div className="bg-gradient-to-tr from-blue-600 to-indigo-500 p-2.5 rounded-xl shadow-lg flex items-center justify-center">
            <Building2 className="w-6 h-6 text-white" />
          </div>
          <div>
            <div className="flex items-center space-x-2">
              <h1 className="text-lg font-bold tracking-tight bg-gradient-to-r from-white via-slate-200 to-blue-400 bg-clip-text text-transparent">
                EVOLO
              </h1>
              <span className="text-xs font-semibold px-2 py-0.5 rounded-full bg-blue-500/20 text-blue-300 border border-blue-500/30">
                By Homecraft
              </span>
            </div>
            <p className="text-xs text-slate-400 truncate max-w-xs sm:max-w-sm">
              {project.settings.name}
            </p>
          </div>
        </div>

        {/* Navigation Tabs */}
        <nav className="flex items-center space-x-1 bg-slate-800/80 p-1 rounded-xl border border-slate-700/60 overflow-x-auto max-w-full">
          {[
            { id: 'settings', label: 'Home & Setup', icon: Compass },
            { id: 'rooms', label: 'Rooms', icon: Layers },
            { id: 'openings', label: 'Doors & Windows', icon: RotateCcw },
            { id: 'furniture', label: 'Furniture', icon: Maximize2 },
            { id: 'plan2d', label: '2D Floor Plan', icon: FileText },
            { id: 'elevations', label: 'Elevations', icon: Building2 },
            { id: 'model3d', label: '3D View', icon: Sparkles },
            { id: 'cost', label: 'Cost & GST', icon: Calculator },
            { id: 'validation', label: 'Checks & AI', icon: Sparkles },
          ].map(tab => {
            const Icon = tab.icon;
            const isActive = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                onClick={() => setActiveTab(tab.id)}
                className={`flex items-center space-x-1.5 px-3 py-1.5 rounded-lg text-xs font-medium transition-all whitespace-nowrap ${
                  isActive 
                    ? 'bg-blue-600 text-white shadow-md' 
                    : 'text-slate-300 hover:text-white hover:bg-slate-700/50'
                }`}
              >
                <Icon className="w-3.5 h-3.5" />
                <span>{tab.label}</span>
              </button>
            );
          })}
        </nav>

        {/* Actions & Utilities */}
        <div className="flex items-center space-x-2">
          
          {/* Unit System Toggle */}
          <button
            onClick={handleUnitToggle}
            className="px-2.5 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 border border-slate-700 text-xs font-medium text-slate-300 transition-colors"
            title="Switch Metric / Imperial"
          >
            {project.settings.unitSystem === 'metric' ? 'Metric (m)' : 'Imperial (ft)'}
          </button>

          {/* AI Advisor Button */}
          <button
            onClick={onOpenAIModal}
            className="flex items-center space-x-1 px-3 py-1.5 rounded-lg bg-gradient-to-r from-purple-600 to-indigo-600 hover:from-purple-500 hover:to-indigo-500 text-white text-xs font-medium shadow-md transition-all"
          >
            <Sparkles className="w-3.5 h-3.5 text-yellow-300 animate-pulse" />
            <span>AI Advisor</span>
          </button>

          {/* Project Load / Sample Dropdown */}
          <div className="relative">
            <button
              onClick={() => { setShowLoadMenu(!showLoadMenu); setShowExportMenu(false); }}
              className="flex items-center space-x-1 px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 border border-slate-700 text-xs font-medium text-slate-200"
            >
              <FolderOpen className="w-3.5 h-3.5 text-blue-400" />
              <span>Project</span>
            </button>
            {showLoadMenu && (
              <div className="absolute right-0 mt-2 w-56 bg-slate-800 border border-slate-700 rounded-xl shadow-2xl py-2 z-50">
                <button
                  onClick={() => { handleNewProject(); setShowLoadMenu(false); }}
                  className="w-full text-left px-4 py-2 text-xs text-slate-200 hover:bg-slate-700 flex items-center space-x-2"
                >
                  <Building2 className="w-3.5 h-3.5 text-blue-400" />
                  <span>Create New Project</span>
                </button>
                <button
                  onClick={() => fileInputRef.current?.click()}
                  className="w-full text-left px-4 py-2 text-xs text-slate-200 hover:bg-slate-700 flex items-center space-x-2"
                >
                  <FolderOpen className="w-3.5 h-3.5 text-emerald-400" />
                  <span>Open Project File (JSON)</span>
                </button>
                <input ref={fileInputRef} type="file" accept=".json,application/json" className="hidden" onChange={handleImportJSON} />
                <div className="border-t border-slate-700 my-1"></div>
                <div className="px-4 py-1 text-[10px] font-semibold text-slate-400 uppercase tracking-wider">
                  Sample Projects
                </div>
                {SAMPLE_PROJECTS.map(sample => (
                  <button
                    key={sample.id}
                    onClick={() => handleLoadSample(sample)}
                    className="w-full text-left px-4 py-2 text-xs text-slate-300 hover:bg-slate-700 hover:text-white truncate"
                  >
                    {sample.settings.name}
                  </button>
                ))}
              </div>
            )}
          </div>

          {/* Export Dropdown */}
          <div className="relative">
            <button
              onClick={() => { setShowExportMenu(!showExportMenu); setShowLoadMenu(false); }}
              className="flex items-center space-x-1 px-3 py-1.5 rounded-lg bg-blue-600 hover:bg-blue-500 text-white text-xs font-medium shadow"
            >
              <Download className="w-3.5 h-3.5" />
              <span>Export</span>
            </button>
            {showExportMenu && (
              <div className="absolute right-0 mt-2 w-48 bg-slate-800 border border-slate-700 rounded-xl shadow-2xl py-2 z-50">
                <button
                  onClick={() => { handleSaveJSON(); setShowExportMenu(false); }}
                  className="w-full text-left px-4 py-2 text-xs text-slate-200 hover:bg-slate-700 flex items-center space-x-2"
                >
                  <Save className="w-3.5 h-3.5 text-blue-400" />
                  <span>Save Project (JSON)</span>
                </button>
                <button
                  onClick={() => { handlePrint(); setShowExportMenu(false); }}
                  className="w-full text-left px-4 py-2 text-xs text-slate-200 hover:bg-slate-700 flex items-center space-x-2"
                >
                  <FileText className="w-3.5 h-3.5 text-emerald-400" />
                  <span>Print / PDF Floor Plan</span>
                </button>
              </div>
            )}
          </div>

        </div>

      </div>
    </header>
  );
};
