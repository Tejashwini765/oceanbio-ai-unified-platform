import React from 'react';
import { 
  Waves, 
  LayoutDashboard, 
  Database, 
  GitMerge, 
  Search,
  BarChart3,
  LogOut,
  User as UserIcon
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import Badge from './common/Badge';

export default function Header({ activeTab, setActiveTab }) {
  const { user, logout } = useAuth();

  const navItems = [
    { id: 'dashboard', label: 'Dashboard', icon: LayoutDashboard },
    { id: 'datasets', label: 'Dataset Management', icon: Database },
    { id: 'entity-resolution', label: 'Entity Resolution', icon: GitMerge },
    { id: 'search', label: 'Unified Search', icon: Search },
    { id: 'visualizations', label: 'Visualizations & GIS', icon: BarChart3 },
  ];

  return (
    <header className="border-b border-slate-800/80 bg-slate-950/95 backdrop-blur-md sticky top-0 z-50">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
        <div className="flex flex-col lg:flex-row lg:items-center lg:justify-between py-3 gap-3">
          {/* Logo & Platform Identity */}
          <div 
            className="flex items-center space-x-3 cursor-pointer select-none group" 
            onClick={() => setActiveTab('dashboard')}
          >
            <div className="w-9 h-9 rounded-xl bg-gradient-to-br from-cyan-500 to-blue-700 flex items-center justify-center text-white shadow-sm shadow-cyan-500/20 group-hover:from-cyan-400 group-hover:to-blue-600 transition-all">
              <Waves className="w-5 h-5 text-cyan-50" />
            </div>
            <div>
              <div className="flex items-baseline space-x-1.5">
                <span className="text-lg font-bold tracking-tight text-white font-mono">
                  OceanBio<span className="text-cyan-400">.AI</span>
                </span>
              </div>
              <p className="text-xs text-slate-400 tracking-normal font-sans">
                Unified Oceanographic, Fisheries &amp; Biodiversity Intelligence Platform
              </p>
            </div>
          </div>

          {/* 4-Page Navigation and User Controls */}
          <div className="flex flex-wrap items-center justify-between lg:justify-end gap-3">
            {/* 4 Navigation Tabs */}
            <nav className="flex items-center space-x-1 overflow-x-auto scrollbar-none py-0.5">
              {navItems.map((item) => {
                const Icon = item.icon;
                const isActive = activeTab === item.id;
                return (
                  <button
                    key={item.id}
                    onClick={() => setActiveTab(item.id)}
                    className={`flex items-center space-x-2 px-3 py-1.5 text-xs sm:text-sm font-medium rounded-lg transition-all duration-150 whitespace-nowrap ${
                      isActive
                        ? 'bg-cyan-500/10 text-cyan-300 border border-cyan-500/30'
                        : 'text-slate-400 hover:text-slate-200 hover:bg-slate-800/50 border border-transparent'
                    }`}
                  >
                    <Icon className={`w-3.5 h-3.5 ${isActive ? 'text-cyan-400' : 'text-slate-500'}`} />
                    <span>{item.label}</span>
                  </button>
                );
              })}
            </nav>

            {/* User Profile & Logout Action */}
            {user && (
              <div className="flex items-center space-x-2 pl-2 border-l border-slate-800">
                <div className="hidden sm:flex items-center space-x-2 px-2.5 py-1 rounded-lg bg-slate-900 border border-slate-800 text-xs">
                  <UserIcon className="w-3.5 h-3.5 text-cyan-400" />
                  <span className="text-slate-200 font-medium truncate max-w-[120px]">
                    {user.full_name || user.email.split('@')[0]}
                  </span>
                  <Badge variant={user.role === 'admin' ? 'cyan' : 'neutral'} size="xs">
                    {user.role}
                  </Badge>
                </div>

                <button
                  onClick={logout}
                  className="p-1.5 sm:px-2.5 sm:py-1 rounded-lg bg-slate-900 hover:bg-red-950/60 border border-slate-800 hover:border-red-800/80 text-slate-400 hover:text-red-300 transition-all text-xs flex items-center space-x-1.5"
                  title="Sign out of OceanBio.AI"
                >
                  <LogOut className="w-3.5 h-3.5" />
                  <span className="hidden sm:inline">Logout</span>
                </button>
              </div>
            )}
          </div>
        </div>
      </div>
    </header>
  );
}
