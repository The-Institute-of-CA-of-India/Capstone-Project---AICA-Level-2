import React, { useState } from 'react';
import { Sparkles, CheckCircle2, AlertTriangle, ShieldAlert, Cpu } from 'lucide-react';
import { Project } from '../types';
import { validateProject } from '../utils/geometry';

interface ValidationTabProps {
  project: Project;
  onOpenAIModal: () => void;
}

export const ValidationTab: React.FC<ValidationTabProps> = ({ project, onOpenAIModal }) => {
  const issues = validateProject(project);

  const totalArea = project.rooms.reduce((acc, r) => acc + (r.length * r.width), 0);

  return (
    <div className="max-w-5xl mx-auto p-6 space-y-6">
      
      {/* Header Banner */}
      <div className="bg-gradient-to-r from-slate-900 via-indigo-950 to-blue-950 p-6 rounded-2xl text-white shadow-xl flex flex-col md:flex-row justify-between items-start md:items-center gap-4 border border-slate-800">
        <div>
          <h2 className="text-xl font-bold flex items-center space-x-2">
            <ShieldAlert className="w-6 h-6 text-blue-400" />
            <span>Project Validation & AI Advisor</span>
          </h2>
          <p className="text-sm text-slate-300 mt-1">
            Automatic geometric verification, clearance checks, and Gemini AI professional interior design recommendations.
          </p>
        </div>

        <button
          onClick={onOpenAIModal}
          className="flex items-center space-x-2 px-5 py-2.5 bg-gradient-to-r from-purple-600 to-indigo-600 hover:from-purple-500 hover:to-indigo-500 text-white rounded-xl font-medium text-sm shadow-xl transition-all"
        >
          <Sparkles className="w-4 h-4 text-yellow-300 animate-pulse" />
          <span>Ask AI Design Advisor</span>
        </button>
      </div>

      {/* Summary Stats */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-6">
        <div className="bg-white p-6 rounded-2xl shadow-sm border border-slate-200">
          <span className="text-xs font-semibold text-slate-500 uppercase tracking-wider">Total Built Area</span>
          <p className="text-2xl font-extrabold text-slate-900 mt-1">{totalArea.toFixed(1)} m²</p>
          <span className="text-xs text-slate-500 font-medium">({(totalArea * 10.764).toFixed(0)} sq ft)</span>
        </div>

        <div className="bg-white p-6 rounded-2xl shadow-sm border border-slate-200">
          <span className="text-xs font-semibold text-slate-500 uppercase tracking-wider">Rooms Count</span>
          <p className="text-2xl font-extrabold text-slate-900 mt-1">{project.rooms.length}</p>
          <span className="text-xs text-slate-500 font-medium">Ground / Multi-level</span>
        </div>

        <div className="bg-white p-6 rounded-2xl shadow-sm border border-slate-200">
          <span className="text-xs font-semibold text-slate-500 uppercase tracking-wider">Openings & Furniture</span>
          <p className="text-2xl font-extrabold text-slate-900 mt-1">{project.openings.length} doors/windows</p>
          <span className="text-xs text-slate-500 font-medium">{project.furniture.length} furniture items</span>
        </div>
      </div>

      {/* Validation Issues List */}
      <div className="bg-white rounded-2xl shadow-sm border border-slate-200 overflow-hidden">
        <div className="p-4 border-b border-slate-200 font-bold text-slate-800 text-sm flex items-center justify-between">
          <span>Geometric & Consistency Audit</span>
          <span className="text-xs font-semibold px-2.5 py-1 rounded-full bg-slate-100 text-slate-700">
            {issues.length} Check{issues.length === 1 ? '' : 's'}
          </span>
        </div>

        <div className="divide-y divide-slate-100">
          {issues.map(issue => {
            const isError = issue.severity === 'error';
            const isWarning = issue.severity === 'warning';
            return (
              <div key={issue.id} className="p-4 flex items-start space-x-3 hover:bg-slate-50 transition-colors">
                <div className="mt-0.5">
                  {isError ? (
                    <ShieldAlert className="w-5 h-5 text-rose-600" />
                  ) : isWarning ? (
                    <AlertTriangle className="w-5 h-5 text-amber-500" />
                  ) : (
                    <CheckCircle2 className="w-5 h-5 text-emerald-600" />
                  )}
                </div>
                <div>
                  <h4 className="font-semibold text-slate-900 text-sm">{issue.title}</h4>
                  <p className="text-xs text-slate-600 mt-0.5">{issue.message}</p>
                </div>
              </div>
            );
          })}
        </div>
      </div>

    </div>
  );
};
