import { Project, ValidationIssue } from '../types';

export function formatDimension(meters: number, unitSystem: 'metric' | 'imperial'): string {
  if (unitSystem === 'imperial') {
    const totalInches = meters * 39.3701;
    const feet = Math.floor(totalInches / 12);
    const inches = Math.round(totalInches % 12);
    return `${feet} ft ${inches} in`;
  } else {
    if (meters >= 1) {
      return `${meters.toFixed(2)} m`;
    } else {
      return `${(meters * 100).toFixed(0)} cm`;
    }
  }
}

export function parseDimensionInput(valueStr: string, unitSystem: 'metric' | 'imperial'): number {
  const val = parseFloat(valueStr);
  if (isNaN(val) || val <= 0) return 1.0;
  if (unitSystem === 'imperial') {
    // assume user typed feet
    return val * 0.3048;
  } else {
    return val;
  }
}

export function convertToDisplayNumber(meters: number, unitSystem: 'metric' | 'imperial'): number {
  if (unitSystem === 'imperial') {
    return Number((meters * 3.28084).toFixed(1)); // feet
  } else {
    return Number(meters.toFixed(2)); // meters
  }
}

export function validateProject(project: Project): ValidationIssue[] {
  const issues: ValidationIssue[] = [];
  const { settings, rooms, openings, furniture } = project;

  // 1. Check building dimensions
  if (settings.buildingLength <= 0 || settings.buildingWidth <= 0) {
    issues.push({
      id: 'val-building-dims',
      severity: 'error',
      title: 'Invalid Building Dimensions',
      message: 'Overall building length and width must be greater than zero.'
    });
  }

  // 2. Check rooms bounds vs building
  rooms.forEach((room) => {
    if (room.length <= 0 || room.width <= 0) {
      issues.push({
        id: `val-room-size-${room.id}`,
        severity: 'error',
        title: `Invalid Room Size: ${room.name}`,
        message: 'Room length and width must be positive values.',
        targetId: room.id
      });
    }

    if (room.x + room.length > settings.buildingLength || room.y + room.width > settings.buildingWidth) {
      issues.push({
        id: `val-room-bounds-${room.id}`,
        severity: 'warning',
        title: `Room Outside Boundary: ${room.name}`,
        message: `${room.name} extends beyond the overall building perimeter (${settings.buildingLength}m x ${settings.buildingWidth}m).`,
        targetId: room.id
      });
    }
  });

  // 3. Check room overlaps
  for (let i = 0; i < rooms.length; i++) {
    for (let j = i + 1; j < rooms.length; j++) {
      const r1 = rooms[i];
      const r2 = rooms[j];
      if (r1.floorIndex === r2.floorIndex) {
        const overlapX = r1.x < r2.x + r2.length && r1.x + r1.length > r2.x;
        const overlapY = r1.y < r2.y + r2.width && r1.y + r1.width > r2.y;
        if (overlapX && overlapY) {
          issues.push({
            id: `val-overlap-${r1.id}-${r2.id}`,
            severity: 'warning',
            title: 'Room Overlap Detected',
            message: `"${r1.name}" and "${r2.name}" overlap on floor ${r1.floorIndex + 1}.`
          });
        }
      }
    }
  }

  // 4. Check openings bounds
  openings.forEach((op) => {
    const parentRoom = rooms.find(r => r.id === op.roomId);
    if (!parentRoom) {
      issues.push({
        id: `val-op-room-${op.id}`,
        severity: 'error',
        title: 'Orphan Opening',
        message: `Opening "${op.name || op.type}" is not attached to a valid room.`
      });
      return;
    }

    let wallMaxLen = 0;
    if (op.wall === 'north' || op.wall === 'south') wallMaxLen = parentRoom.length;
    else wallMaxLen = parentRoom.width;

    if (op.offset + op.width > wallMaxLen) {
      issues.push({
        id: `val-op-overflow-${op.id}`,
        severity: 'warning',
        title: `Opening Exceeds Wall: ${parentRoom.name}`,
        message: `${op.type} (${op.width}m width at offset ${op.offset}m) exceeds the ${op.wall} wall length (${wallMaxLen}m).`,
        targetId: op.id
      });
    }
  });

  // 5. Check furniture bounds
  furniture.forEach((furn) => {
    const parentRoom = rooms.find(r => r.id === furn.roomId);
    if (parentRoom) {
      if (furn.x + furn.width > parentRoom.length || furn.y + furn.depth > parentRoom.width) {
        issues.push({
          id: `val-furn-bounds-${furn.id}`,
          severity: 'info',
          title: `Furniture Out of Bounds: ${furn.name}`,
          message: `${furn.name} extends outside room "${parentRoom.name}" boundaries.`,
          targetId: furn.id
        });
      }
    }
  });

  if (issues.length === 0) {
    issues.push({
      id: 'val-success-all',
      severity: 'info',
      title: 'Project Integrity Verified',
      message: 'All rooms, openings, and furniture placements are valid with no geometric conflicts.'
    });
  }

  return issues;
}
