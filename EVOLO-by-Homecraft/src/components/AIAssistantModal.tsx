import React, { useState, useEffect } from 'react';
import { Sparkles, X, Cpu, Loader2, Lightbulb } from 'lucide-react';
import { Project } from '../types';

interface AIAssistantModalProps {
  isOpen: boolean;
  onClose: () => void;
  project: Project;
}

export const AIAssistantModal: React.FC<AIAssistantModalProps> = ({ isOpen, onClose, project }) => {
  const [activeTab, setActiveTab] = useState<'advice' | 'extras'>('advice');
  const [loading, setLoading] = useState(false);
  const [advice, setAdvice] = useState<string>('');
  const [extras, setExtras] = useState<Array<{ title: string; description: string }>>([]);

  useEffect(() => {
    if (isOpen && !advice) {
      fetchAdvice();
      fetchExtras();
    }
  }, [isOpen]);

  const fetchAdvice = async () => {
    setLoading(true);
    try {
      const res = await fetch('/api/ai-advice', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          projectSummary: {
            name: project.settings.name,
            dimensions: `${project.settings.buildingLength}m x ${project.settings.buildingWidth}m`,
            rooms: project.rooms.map(r => ({ name: r.name, type: r.type, size: `${r.length}x${r.width}m`, finishes: r.wallFinish })),
            furnitureCount: project.furniture.length
          }
        })
      });
      const data = await res.json();
      setAdvice(data.advice || 'No recommendations returned.');
    } catch (err) {
      console.error(err);
      setAdvice('Failed to connect to Gemini AI Advisor.');
    } finally {
      setLoading(false);
    }
  };

  const fetchExtras = async () => {
    try {
      const res = await fetch('/api/ai-extra-suggestions', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          projectSummary: {
            name: project.settings.name,
            rooms: project.rooms.map(r => r.name)
          }
        })
      });
      const data = await res.json();
      if (Array.isArray(data.suggestions)) {
        setExtras(data.suggestions);
      }
    } catch (err) {
      console.error(err);
    }
  };

  if (!isOpen) return null;

  return (
    <div className="fixed inset-0 z-50 bg-slate-950/70 backdrop-blur-sm flex items-center justify-center p-4">
      <div className="bg-white rounded-2xl shadow-2xl border border-slate-200 w-full max-w-2xl overflow-hidden flex flex-col max-h-[85vh]">
        
        {/* Modal Header */}
        <div className="bg-gradient-to-r from-slate-900 via-indigo-950 to-blue-950 p-5 text-white flex items-center justify-between">
          <div className="flex items-center space-x-2">
            <Sparkles className="w-5 h-5 text-yellow-300 animate-pulse" />
            <h3 className="font-bold text-base">Gemini AI Architectural & Modular Advisor</h3>
          </div>
          <button
            onClick={onClose}
            className="p-1.5 text-slate-400 hover:text-white rounded-lg hover:bg-slate-800 transition-colors"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Sub-tabs */}
        <div className="bg-slate-100 p-2 border-b border-slate-200 flex space-x-2 px-6">
          <button
            onClick={() => setActiveTab('advice')}
            className={`px-4 py-1.5 rounded-xl text-xs font-semibold transition-all ${
              activeTab === 'advice' ? 'bg-blue-600 text-white shadow' : 'text-slate-600 hover:text-slate-900'
            }`}
          >
            Design & Layout Advice
          </button>
          <button
            onClick={() => setActiveTab('extras')}
            className={`px-4 py-1.5 rounded-xl text-xs font-semibold transition-all flex items-center space-x-1 ${
              activeTab === 'extras' ? 'bg-purple-600 text-white shadow' : 'text-slate-600 hover:text-slate-900'
            }`}
          >
            <Lightbulb className="w-3.5 h-3.5 text-yellow-300" />
            <span>AI Extra Modular Upgrades ({extras.length})</span>
          </button>
        </div>

        {/* Modal Body */}
        <div className="p-6 overflow-y-auto space-y-4 flex-1">
          {activeTab === 'advice' ? (
            loading ? (
              <div className="py-16 flex flex-col items-center justify-center space-y-3">
                <Loader2 className="w-8 h-8 text-blue-600 animate-spin" />
                <p className="text-sm font-medium text-slate-600">Analyzing architectural layout and generating recommendations...</p>
              </div>
            ) : (
              <div className="prose prose-slate max-w-none text-sm leading-relaxed whitespace-pre-wrap">
                {advice}
              </div>
            )
          ) : (
            <div className="space-y-4">
              <h4 className="font-bold text-slate-900 text-sm">Recommended Extra Modular Enhancements</h4>
              <div className="grid grid-cols-1 gap-3">
                {extras.map((item, idx) => (
                  <div key={idx} className="bg-purple-50/50 border border-purple-200 p-4 rounded-xl space-y-1">
                    <h5 className="font-bold text-purple-950 text-sm flex items-center space-x-2">
                      <Sparkles className="w-4 h-4 text-purple-600" />
                      <span>{item.title}</span>
                    </h5>
                    <p className="text-xs text-purple-900/80 leading-relaxed">{item.description}</p>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>

        {/* Modal Footer */}
        <div className="p-4 bg-slate-50 border-t border-slate-200 flex justify-between items-center">
          <button
            onClick={() => { fetchAdvice(); fetchExtras(); }}
            className="px-4 py-2 bg-slate-200 hover:bg-slate-300 text-slate-700 rounded-xl text-xs font-medium transition-colors flex items-center space-x-1"
          >
            <Cpu className="w-3.5 h-3.5" />
            <span>Regenerate AI Suggestions</span>
          </button>
          <button
            onClick={onClose}
            className="px-5 py-2 bg-blue-600 hover:bg-blue-500 text-white rounded-xl text-xs font-medium shadow"
          >
            Close
          </button>
        </div>

      </div>
    </div>
  );
};
