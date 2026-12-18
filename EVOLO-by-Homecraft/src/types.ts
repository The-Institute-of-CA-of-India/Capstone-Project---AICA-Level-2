export type UnitSystem = 'metric' | 'imperial'; // metric: meters/cm, imperial: feet/inches

export interface Room {
  id: string;
  name: string;
  type: 
    | 'Kitchen'
    | 'Living room'
    | 'Dining room'
    | 'Bedroom'
    | 'Bathroom'
    | 'Toilet'
    | 'Utility'
    | 'Study'
    | 'Hallway'
    | 'Balcony'
    | 'Storage'
    | 'Garage'
    | 'Other';
  floorIndex: number;
  length: number; // in meters (internal unit)
  width: number;
  height: number;
  x: number; // position on floor plan (meters from top-left)
  y: number;
  wallFinish: string;
  floorFinish: string;
  ceilingFinish: string;
  notes?: string;
  color?: string; // hex color for 2D/3D
}

export interface DoorWindow {
  id: string;
  type: 'door' | 'window' | 'opening';
  roomId: string; // parent room or exterior wall
  wall: 'north' | 'south' | 'east' | 'west';
  offset: number; // distance from wall start corner (meters)
  width: number; // meters
  height: number; // meters
  sillHeight?: number; // for windows (meters from floor)
  swingDirection?: 'in-left' | 'in-right' | 'out-left' | 'out-right' | 'sliding';
  name?: string;
}

export interface FurnitureItem {
  id: string;
  name: string;
  category: 'Kitchen' | 'Living' | 'Bedroom' | 'Bathroom' | 'Dining' | 'Office' | 'Outdoor' | 'Custom';
  roomId: string; // which room it belongs to
  width: number; // meters (X)
  depth: number; // meters (Z)
  height: number; // meters (Y)
  x: number; // offset relative to room x (meters)
  y: number; // offset relative to room y (meters)
  rotation: number; // degrees (0, 90, 180, 270)
  finish: string; // color or material name
  showIn2D: boolean;
  showIn3D: boolean;
}

export interface Floor {
  index: number;
  name: string;
  height: number; // ceiling height in meters
}

export interface ProjectSettings {
  name: string;
  address: string;
  notes: string;
  unitSystem: UnitSystem;
  buildingLength: number; // overall width (X) in meters
  buildingWidth: number; // overall depth (Z) in meters
  floorsCount: number;
  floors: Floor[];
  exteriorWallThickness: number; // meters (e.g. 0.25)
  interiorWallThickness: number; // meters (e.g. 0.12)
  northAngle: number; // degrees
  scale: string; // e.g. "1:50"
}

export interface CostRates {
  door: number; // Rs per m2 of door
  window: number; // Rs per m2 of window
  opening: number; // Rs per m2 of open archway or grill
}

export interface Costing {
  clientName: string;
  quotationNo: string;
  budget: number; // client budget in Rs
  gstRate: number; // percent
  contingencyPct: number; // percent
  interState: boolean; // true: IGST, false: CGST + SGST
  advancePct: number; // payment milestone: on order
  progressPct: number; // payment milestone: on progress
  rates: CostRates;
  roomRates: Record<string, { floor?: number; wall?: number; ceiling?: number }>; // overrides, Rs per m2
  furnitureRates: Record<string, number>; // overrides, Rs per item
}

export interface Project {
  id: string;
  createdAt: string;
  updatedAt: string;
  settings: ProjectSettings;
  rooms: Room[];
  openings: DoorWindow[];
  furniture: FurnitureItem[];
  costing?: Costing;
}

export interface ValidationIssue {
  id: string;
  severity: 'error' | 'warning' | 'info';
  title: string;
  message: string;
  targetId?: string; // room or opening or furniture id
}
