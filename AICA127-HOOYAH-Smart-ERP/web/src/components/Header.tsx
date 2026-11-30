import React from 'react';
import { 
  Menu, 
  PanelLeftClose, 
  MapPin, 
  Database, 
  Bell, 
  Settings, 
  CheckCircle2, 
  AlertTriangle 
} from 'lucide-react';
import { UserProfile } from '../types';

interface HeaderProps {
  activeTab: string;
  user: UserProfile;
  isCollapsed: boolean;
  setIsCollapsed: (collapsed: boolean) => void;
  onOpenSettings: () => void;
  isSupabaseConnected: boolean;
}

export const Header: React.FC<HeaderProps> = ({
  activeTab,
  user,
  isCollapsed,
  setIsCollapsed,
  onOpenSettings,
  isSupabaseConnected,
}) => {
  const getModuleTitle = (tab: string) => {
    switch (tab) {
      case 'dashboard': return 'Executive MIS & Plant Dashboard';
      case 'scan_invoice': return 'AI Supplier Invoice Scanning';
      case 'invoices': return 'Invoice Review & Owner Approval';
      case 'raw_materials': return 'Raw Material Inventory & Weighted Costing';
      case 'finished_goods': return 'Finished Goods Catalog & Stock Valuation';
      case 'reports': return 'Purchase, Sales & GST GSTR Reports';
      case 'costing': return 'Production Batch Costing & BOM Analysis';
      case 'payroll': return 'Wayanad Factory Attendance & Payroll';
      case 'financials': return 'Trial Balance, P&L & Balance Sheet (INR)';
      case 'opening_balances': return 'Opening Balance Review & Approval';
      default: return 'Owner Portal';
    }
  };

  return (
    <header className="bg-white border-b border-slate-200 h-16 px-6 flex items-center justify-between sticky top-0 z-10 shadow-xs">
      <div className="flex items-center space-x-4">
        <button
          onClick={() => setIsCollapsed(!isCollapsed)}
          className="p-2 text-slate-600 hover:text-slate-900 hover:bg-slate-100 rounded-lg transition-colors"
          title="Toggle Sidebar"
        >
          {isCollapsed ? <Menu className="w-5 h-5" /> : <PanelLeftClose className="w-5 h-5" />}
        </button>

        <div className="hidden sm:flex items-center space-x-2 bg-slate-100 px-3 py-1.5 rounded-full text-xs font-medium text-slate-700">
          <MapPin className="w-3.5 h-3.5 text-teal-600" />
          <span>Wayanad Plant, Kalpetta, Kerala</span>
        </div>

        <h2 className="text-lg font-bold text-slate-900 tracking-tight hidden md:block">
          {getModuleTitle(activeTab)}
        </h2>
      </div>

      <div className="flex items-center space-x-3">
        {/* Database Status Badge */}
        <button
          onClick={onOpenSettings}
          className={`flex items-center space-x-2 px-3 py-1.5 rounded-full text-xs font-semibold transition-all border shadow-xs ${
            isSupabaseConnected
              ? 'bg-emerald-50 text-emerald-700 border-emerald-200 hover:bg-emerald-100'
              : 'bg-teal-50 text-teal-800 border-teal-200 hover:bg-teal-100'
          }`}
          title="Configure Supabase Database"
        >
          <Database className="w-3.5 h-3.5" />
          <span>{isSupabaseConnected ? 'Supabase Connected' : 'Demo Mode (Wayanad Live)'}</span>
          {isSupabaseConnected ? (
            <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600" />
          ) : (
            <span className="w-2 h-2 rounded-full bg-teal-500 animate-pulse"></span>
          )}
        </button>

        <button
          onClick={onOpenSettings}
          className="p-2 text-slate-600 hover:text-teal-600 hover:bg-slate-100 rounded-lg transition-colors relative"
          title="Settings & Supabase Connection"
        >
          <Settings className="w-5 h-5" />
        </button>
      </div>
    </header>
  );
};
