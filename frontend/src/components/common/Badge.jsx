import React from 'react';

export default function Badge({ variant = 'neutral', children, size = 'sm', className = '' }) {
  const baseClasses = 'inline-flex items-center font-medium rounded-full transition-colors';
  
  const sizeClasses = {
    xs: 'px-2 py-0.5 text-[10px]',
    sm: 'px-2.5 py-0.5 text-xs',
    md: 'px-3 py-1 text-sm',
  };

  const variantClasses = {
    // Decisions & statuses
    match: 'bg-emerald-950/80 text-emerald-300 border border-emerald-800/60',
    verification: 'bg-amber-950/80 text-amber-300 border border-amber-800/60',
    different: 'bg-slate-800/90 text-slate-300 border border-slate-700/60',
    mismatch: 'bg-rose-950/80 text-rose-300 border border-rose-800/60',
    unavailable: 'bg-amber-950/70 text-amber-300/90 border border-amber-800/40',
    completed: 'bg-teal-950/80 text-teal-300 border border-teal-800/60',
    failed: 'bg-red-950/80 text-red-300 border border-red-800/60',
    processing: 'bg-cyan-950/80 text-cyan-300 border border-cyan-800/60 animate-pulse',
    // Domain types
    oceanographic: 'bg-cyan-950/70 text-cyan-300 border border-cyan-800/50',
    biodiversity: 'bg-emerald-950/70 text-emerald-300 border border-emerald-800/50',
    fisheries: 'bg-blue-950/70 text-blue-300 border border-blue-800/50',
    molecular: 'bg-purple-950/70 text-purple-300 border border-purple-800/50',
    // Generic
    neutral: 'bg-slate-800 text-slate-300 border border-slate-700',
    cyan: 'bg-cyan-950 text-cyan-400 border border-cyan-800',
    teal: 'bg-teal-950 text-teal-400 border border-teal-800',
  };

  const selectedVariant = variantClasses[variant.toLowerCase()] || variantClasses.neutral;

  return (
    <span className={`${baseClasses} ${sizeClasses[size] || sizeClasses.sm} ${selectedVariant} ${className}`}>
      {children}
    </span>
  );
}
