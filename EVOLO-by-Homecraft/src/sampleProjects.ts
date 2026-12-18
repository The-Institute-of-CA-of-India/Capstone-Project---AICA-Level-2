import { Project } from './types';

export const SAMPLE_PROJECTS: Project[] = [
  {
    id: 'sample-kitchen-1',
    createdAt: new Date().toISOString(),
    updatedAt: new Date().toISOString(),
    settings: {
      name: 'Compact U-Kitchen with Study (Sample)',
      address: 'Sample project',
      notes: 'Sample U-shaped kitchen with refrigerator, hob, sink and tall pantry, plus an adjoining study.',
      unitSystem: 'metric',
      buildingLength: 10.0,
      buildingWidth: 6.0,
      floorsCount: 1,
      floors: [{ index: 0, name: 'Ground Floor', height: 3.0 }],
      exteriorWallThickness: 0.25,
      interiorWallThickness: 0.12,
      northAngle: 0,
      scale: '1:50',
    },
    rooms: [
      {
        id: 'k-room-1',
        name: 'Kitchen & Utility',
        type: 'Kitchen',
        floorIndex: 0,
        length: 5.5,
        width: 4.5,
        height: 3.0,
        x: 0.5,
        y: 0.5,
        wallFinish: 'Ceramic Subway Tile & White Emulsion',
        floorFinish: 'Beige Marble Polished Tile',
        ceilingFinish: 'Plaster White with Recessed Spotlights',
        notes: 'U-shaped kitchen layout.',
        color: '#e0f2fe'
      },
      {
        id: 'k-room-2',
        name: 'Study / Puja Area',
        type: 'Study',
        floorIndex: 0,
        length: 3.0,
        width: 2.5,
        height: 3.0,
        x: 6.0,
        y: 0.5,
        wallFinish: 'Soft Off-White',
        floorFinish: 'Engineered Timber',
        ceilingFinish: 'Standard White',
        notes: 'Adjacent study and utility zone.',
        color: '#f3e8ff'
      }
    ],
    openings: [
      { id: 'k-op-1', type: 'door', roomId: 'k-room-1', wall: 'south', offset: 1.0, width: 0.9, height: 2.1, swingDirection: 'in-right', name: 'Kitchen Entry' },
      { id: 'k-op-2', type: 'window', roomId: 'k-room-1', wall: 'north', offset: 1.6, width: 1.5, height: 1.5, sillHeight: 1.0, name: 'Kitchen Window' },
      { id: 'k-op-3', type: 'opening', roomId: 'k-room-1', wall: 'west', offset: 1.0, width: 1.2, height: 2.1, name: 'Utility Grill Opening' }
    ],
    furniture: [
      { id: 'kf-1', name: 'Side-by-Side Refrigerator', category: 'Kitchen', roomId: 'k-room-1', width: 0.9, depth: 0.75, height: 1.8, x: 0.5, y: 0.5, rotation: 0, finish: 'Stainless Steel', showIn2D: true, showIn3D: true },
      { id: 'kf-2', name: 'Hob & Chimney Unit', category: 'Kitchen', roomId: 'k-room-1', width: 1.8, depth: 0.6, height: 0.85, x: 3.0, y: 0.5, rotation: 0, finish: 'Black Glass & Steel', showIn2D: true, showIn3D: true },
      { id: 'kf-3', name: 'Wet Zone Sink & Faucet', category: 'Kitchen', roomId: 'k-room-1', width: 1.2, depth: 0.6, height: 0.85, x: 0.5, y: 2.5, rotation: 0, finish: 'Quartz Counter & Black Sink', showIn2D: true, showIn3D: true },
      { id: 'kf-4', name: 'Tall Pantry Unit', category: 'Kitchen', roomId: 'k-room-1', width: 1.4, depth: 0.6, height: 2.2, x: 3.8, y: 2.5, rotation: 0, finish: 'Soft Blue Laminate', showIn2D: true, showIn3D: true }
    ]
  },
  {
    id: 'sample-villa-1',
    createdAt: new Date().toISOString(),
    updatedAt: new Date().toISOString(),
    settings: {
      name: 'Modern Family Villa (Sample)',
      address: 'Sample address',
      notes: 'Single-story open-concept family residence with attached garage and rear patio.',
      unitSystem: 'metric',
      buildingLength: 15.0,
      buildingWidth: 10.0,
      floorsCount: 1,
      floors: [{ index: 0, name: 'Ground Floor', height: 3.0 }],
      exteriorWallThickness: 0.30,
      interiorWallThickness: 0.15,
      northAngle: 15,
      scale: '1:100',
    },
    rooms: [
      {
        id: 'room-1',
        name: 'Grand Living Room',
        type: 'Living room',
        floorIndex: 0,
        length: 6.0,
        width: 5.0,
        height: 3.0,
        x: 0.5,
        y: 0.5,
        wallFinish: 'Off-White Emulsion',
        floorFinish: 'Light Oak Wood',
        ceilingFinish: 'Plaster White with Cove Lighting',
        notes: 'Double sliding glass doors opening to patio.',
        color: '#fef3c7'
      },
      {
        id: 'room-2',
        name: 'Master Bedroom',
        type: 'Bedroom',
        floorIndex: 0,
        length: 4.5,
        width: 4.0,
        height: 3.0,
        x: 7.0,
        y: 0.5,
        wallFinish: 'Warm Greige',
        floorFinish: 'Plush Wool Carpet',
        ceilingFinish: 'Matte White',
        notes: 'En-suite master bedroom.',
        color: '#e0e7ff'
      }
    ],
    openings: [
      { id: 'op-1', type: 'door', roomId: 'room-1', wall: 'north', offset: 2.0, width: 1.0, height: 2.1, swingDirection: 'in-right', name: 'Main Entry Door' }
    ],
    furniture: [
      { id: 'furn-1', name: 'L-Shaped Sectional Sofa', category: 'Living', roomId: 'room-1', width: 2.8, depth: 1.8, height: 0.85, x: 1.0, y: 1.5, rotation: 0, finish: 'Charcoal Grey Fabric', showIn2D: true, showIn3D: true }
    ]
  }
];
