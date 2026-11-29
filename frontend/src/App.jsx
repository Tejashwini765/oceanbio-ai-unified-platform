import React, { useState } from 'react';
import { AuthProvider, useAuth } from './context/AuthContext';
import Header from './components/Header';
import DashboardView from './components/DashboardView';
import DatasetManagementView from './components/DatasetManagementView';
import EntityResolutionView from './components/EntityResolutionView';
import UnifiedSearchView from './components/UnifiedSearchView';
import VisualizationsView from './components/VisualizationsView';
import LoginView from './components/LoginView';
import { Waves } from 'lucide-react';

function MainApp() {
  const { isAuthenticated, isLoading } = useAuth();
  const [activeTab, setActiveTab] = useState('dashboard');
  const [openUploadOnNav, setOpenUploadOnNav] = useState(false);

  const handleNavigate = (tab, options = {}) => {
    setActiveTab(tab);
    if (options?.openUpload) {
      setOpenUploadOnNav(true);
    }
  };

  if (isLoading) {
    return (
      <div className="min-h-screen bg-slate-950 flex flex-col items-center justify-center text-slate-400 select-none">
        <div className="p-3 rounded-2xl bg-cyan-950/60 border border-cyan-800/80 text-cyan-400 mb-3 animate-pulse">
          <Waves className="w-8 h-8" />
        </div>
        <div className="text-sm font-mono tracking-wider text-slate-300">
          OceanBio<span className="text-cyan-400">.AI</span>
        </div>
        <div className="text-xs text-slate-500 mt-1">Verifying platform credentials...</div>
      </div>
    );
  }

  // Route protection: redirect unauthenticated users to the Login view
  if (!isAuthenticated) {
    return <LoginView />;
  }

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 flex flex-col selection:bg-cyan-500/20 selection:text-cyan-300">
      {/* Platform Header with Navigation Tabs & Auth Controls */}
      <Header activeTab={activeTab} setActiveTab={setActiveTab} />

      {/* Main View Container */}
      <main className="flex-1 max-w-7xl w-full mx-auto px-4 sm:px-6 lg:px-8 py-6">
        {activeTab === 'dashboard' && (
          <DashboardView onNavigate={handleNavigate} />
        )}

        {activeTab === 'datasets' && (
          <DatasetManagementView
            initialOpenUpload={openUploadOnNav}
            onUploadModalOpened={() => setOpenUploadOnNav(false)}
          />
        )}

        {activeTab === 'entity-resolution' && (
          <EntityResolutionView />
        )}

        {activeTab === 'search' && (
          <UnifiedSearchView />
        )}

        {activeTab === 'visualizations' && (
          <VisualizationsView />
        )}
      </main>

      {/* Platform Scientific Footer */}
      <footer className="border-t border-slate-900 bg-slate-950/90 py-5 text-center text-xs text-slate-500">
        <div className="max-w-7xl mx-auto px-4 flex flex-col sm:flex-row items-center justify-between gap-2 text-slate-400">
          <p className="font-medium text-slate-300">
            OceanBio.AI &bull; Unified Oceanographic, Fisheries &amp; Biodiversity Intelligence Platform
          </p>
          <p className="text-[11px] text-slate-500 font-mono">
            Marine Biodiversity Data Science &bull; Semantic Entity Resolution
          </p>
        </div>
      </footer>
    </div>
  );
}

export default function App() {
  return (
    <AuthProvider>
      <MainApp />
    </AuthProvider>
  );
}
