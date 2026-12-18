/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 */

import React, { useEffect, useState } from 'react';
import { Project } from './types';
import { SAMPLE_PROJECTS } from './sampleProjects';
import { Navbar } from './components/Navbar';
import { ProjectSettingsTab } from './components/ProjectSettingsTab';
import { RoomsTab } from './components/RoomsTab';
import { OpeningsTab } from './components/OpeningsTab';
import { FurnitureTab } from './components/FurnitureTab';
import { FloorPlan2DTab } from './components/FloorPlan2DTab';
import { ElevationsTab } from './components/ElevationsTab';
import { Model3DTab } from './components/Model3DTab';
import { CostEstimateTab } from './components/CostEstimateTab';
import { ValidationTab } from './components/ValidationTab';
import { AIAssistantModal } from './components/AIAssistantModal';

const STORAGE_KEY = 'evolo-project-v1';

function loadInitialProject(): Project {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (raw) {
      const p = JSON.parse(raw);
      if (p && p.settings && Array.isArray(p.rooms)) return p as Project;
    }
  } catch {
    /* ignore corrupt or unavailable storage */
  }
  return SAMPLE_PROJECTS[0];
}

export default function App() {
  const [project, setProject] = useState<Project>(loadInitialProject);

  // Autosave so work survives closing the app
  useEffect(() => {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(project));
    } catch {
      /* storage full or blocked */
    }
  }, [project]);

  const [activeTab, setActiveTab] = useState<string>('plan2d');
  const [isAIModalOpen, setIsAIModalOpen] = useState<boolean>(false);

  return (
    <div className="min-h-screen bg-slate-100 text-slate-900 flex flex-col font-sans">
      <Navbar
        project={project}
        setProject={setProject}
        activeTab={activeTab}
        setActiveTab={setActiveTab}
        onOpenAIModal={() => setIsAIModalOpen(true)}
      />

      <main className="flex-1 py-6">
        {activeTab === 'settings' && (
          <ProjectSettingsTab project={project} setProject={setProject} />
        )}
        {activeTab === 'rooms' && (
          <RoomsTab project={project} setProject={setProject} />
        )}
        {activeTab === 'openings' && (
          <OpeningsTab project={project} setProject={setProject} />
        )}
        {activeTab === 'furniture' && (
          <FurnitureTab project={project} setProject={setProject} />
        )}
        {activeTab === 'plan2d' && (
          <FloorPlan2DTab project={project} />
        )}
        {activeTab === 'elevations' && (
          <ElevationsTab project={project} />
        )}
        {activeTab === 'model3d' && (
          <Model3DTab project={project} />
        )}
        {activeTab === 'cost' && (
          <CostEstimateTab project={project} setProject={setProject} />
        )}
        {activeTab === 'validation' && (
          <ValidationTab project={project} onOpenAIModal={() => setIsAIModalOpen(true)} />
        )}
      </main>

      <AIAssistantModal
        isOpen={isAIModalOpen}
        onClose={() => setIsAIModalOpen(false)}
        project={project}
      />
    </div>
  );
}
