import React from 'react';
import { Building2, Compass, Home, Layers, Ruler } from 'lucide-react';
import { Project } from '../types';

interface ProjectSettingsTabProps {
  project: Project;
  setProject: React.Dispatch<React.SetStateAction<Project>>;
}

export const ProjectSettingsTab: React.FC<ProjectSettingsTabProps> = ({ project, setProject }) => {
  const settings = project.settings;

  const handleChange = (field: string, value: any) => {
    setProject(prev => ({
      ...prev,
      updatedAt: new Date().toISOString(),
      settings: {
        ...prev.settings,
        [field]: value
      }
    }));
  };

  return (
    <div className="max-w-5xl mx-auto p-6 space-y-6">
      
      {/* Header Banner */}
      <div className="bg-gradient-to-r from-slate-900 via-blue-950 to-indigo-950 p-6 rounded-2xl text-white shadow-xl border border-slate-800">
        <div className="flex items-center space-x-3 mb-2">
          <Building2 className="w-8 h-8 text-blue-400" />
          <h2 className="text-xl font-bold">Home Project & Architectural Setup</h2>
        </div>
        <p className="text-sm text-slate-300">
          Configure overall building dimensions, floor heights, wall thicknesses, and site orientation. These values serve as the master boundary and coordinate system for 2D drawings and the 3D model.
        </p>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        
        {/* Project Identity */}
        <div className="bg-white p-6 rounded-2xl shadow-sm border border-slate-200 space-y-4">
          <div className="flex items-center space-x-2 text-slate-900 font-semibold border-b pb-3">
            <Home className="w-5 h-5 text-blue-600" />
            <span>Project Identification</span>
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Project Name</label>
            <input
              type="text"
              value={settings.name}
              onChange={e => handleChange('name', e.target.value)}
              className="w-full px-3 py-2 bg-slate-50 border border-slate-300 rounded-lg text-sm text-slate-900 focus:outline-none focus:ring-2 focus:ring-blue-500"
            />
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Property Address / Location</label>
            <input
              type="text"
              value={settings.address}
              onChange={e => handleChange('address', e.target.value)}
              className="w-full px-3 py-2 bg-slate-50 border border-slate-300 rounded-lg text-sm text-slate-900 focus:outline-none focus:ring-2 focus:ring-blue-500"
            />
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Project Notes & Specifications</label>
            <textarea
              rows={3}
              value={settings.notes}
              onChange={e => handleChange('notes', e.target.value)}
              className="w-full px-3 py-2 bg-slate-50 border border-slate-300 rounded-lg text-sm text-slate-900 focus:outline-none focus:ring-2 focus:ring-blue-500"
            />
          </div>
        </div>

        {/* Building Geometry & Scale */}
        <div className="bg-white p-6 rounded-2xl shadow-sm border border-slate-200 space-y-4">
          <div className="flex items-center space-x-2 text-slate-900 font-semibold border-b pb-3">
            <Ruler className="w-5 h-5 text-blue-600" />
            <span>Overall Building Footprint</span>
          </div>

          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Building Length ({settings.unitSystem === 'metric' ? 'meters' : 'feet'})
              </label>
              <input
                type="number"
                step="0.5"
                min="3"
                max="100"
                value={settings.buildingLength}
                onChange={e => handleChange('buildingLength', parseFloat(e.target.value) || 10)}
                className="w-full px-3 py-2 bg-slate-50 border border-slate-300 rounded-lg text-sm text-slate-900 focus:outline-none focus:ring-2 focus:ring-blue-500"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Building Width ({settings.unitSystem === 'metric' ? 'meters' : 'feet'})
              </label>
              <input
                type="number"
                step="0.5"
                min="3"
                max="100"
                value={settings.buildingWidth}
                onChange={e => handleChange('buildingWidth', parseFloat(e.target.value) || 10)}
                className="w-full px-3 py-2 bg-slate-50 border border-slate-300 rounded-lg text-sm text-slate-900 focus:outline-none focus:ring-2 focus:ring-blue-500"
              />
            </div>
          </div>

          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Exterior Wall Thickness (m)</label>
              <input
                type="number"
                step="0.05"
                min="0.1"
                max="0.5"
                value={settings.exteriorWallThickness}
                onChange={e => handleChange('exteriorWallThickness', parseFloat(e.target.value) || 0.25)}
                className="w-full px-3 py-2 bg-slate-50 border border-slate-300 rounded-lg text-sm text-slate-900 focus:outline-none focus:ring-2 focus:ring-blue-500"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Interior Wall Thickness (m)</label>
              <input
                type="number"
                step="0.02"
                min="0.05"
                max="0.3"
                value={settings.interiorWallThickness}
                onChange={e => handleChange('interiorWallThickness', parseFloat(e.target.value) || 0.12)}
                className="w-full px-3 py-2 bg-slate-50 border border-slate-300 rounded-lg text-sm text-slate-900 focus:outline-none focus:ring-2 focus:ring-blue-500"
              />
            </div>
          </div>

          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">North Orientation Angle (°)</label>
              <input
                type="number"
                step="5"
                min="0"
                max="360"
                value={settings.northAngle}
                onChange={e => handleChange('northAngle', parseFloat(e.target.value) || 0)}
                className="w-full px-3 py-2 bg-slate-50 border border-slate-300 rounded-lg text-sm text-slate-900 focus:outline-none focus:ring-2 focus:ring-blue-500"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Drawing Scale</label>
              <select
                value={settings.scale}
                onChange={e => handleChange('scale', e.target.value)}
                className="w-full px-3 py-2 bg-slate-50 border border-slate-300 rounded-lg text-sm text-slate-900 focus:outline-none focus:ring-2 focus:ring-blue-500"
              >
                <option value="1:50">1:50 (Detailed)</option>
                <option value="1:100">1:100 (Standard)</option>
                <option value="1:200">1:200 (Overview)</option>
              </select>
            </div>
          </div>

        </div>

      </div>

    </div>
  );
};
