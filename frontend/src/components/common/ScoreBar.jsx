import React from 'react';

export default function ScoreBar({
  value,
  label = null,
  showValue = true,
  precision = 3,
  size = 'md',
  colorScheme = 'auto',
}) {
  if (value === null || value === undefined || isNaN(value)) {
    return <span className="text-slate-500 text-xs italic">N/A</span>;
  }

  const numVal = Math.max(0, Math.min(1, Number(value)));
  const percentage = (numVal * 100).toFixed(1);

  // Dynamic color coding based on threshold or explicit scheme
  let barColor = 'bg-cyan-500';
  let textColor = 'text-cyan-400';

  if (colorScheme === 'auto') {
    if (numVal >= 0.85) {
      barColor = 'bg-emerald-500';
      textColor = 'text-emerald-400';
    } else if (numVal >= 0.65) {
      barColor = 'bg-teal-500';
      textColor = 'text-teal-400';
    } else if (numVal >= 0.45) {
      barColor = 'bg-amber-500';
      textColor = 'text-amber-400';
    } else {
      barColor = 'bg-slate-600';
      textColor = 'text-slate-400';
    }
  } else if (colorScheme === 'emerald') {
    barColor = 'bg-emerald-500';
    textColor = 'text-emerald-400';
  } else if (colorScheme === 'cyan') {
    barColor = 'bg-cyan-500';
    textColor = 'text-cyan-400';
  } else if (colorScheme === 'amber') {
    barColor = 'bg-amber-500';
    textColor = 'text-amber-400';
  }

  const heightClasses = {
    sm: 'h-1.5',
    md: 'h-2',
    lg: 'h-3',
  };

  return (
    <div className="w-full">
      {(label || showValue) && (
        <div className="flex justify-between items-center text-xs mb-1 font-mono">
          {label && <span className="text-slate-400">{label}</span>}
          {showValue && (
            <span className={`font-semibold ${textColor}`}>
              {numVal.toFixed(precision)}
            </span>
          )}
        </div>
      )}
      <div className={`w-full bg-slate-800 rounded-full overflow-hidden ${heightClasses[size] || heightClasses.md} border border-slate-700/50`}>
        <div
          className={`${barColor} h-full rounded-full transition-all duration-500 ease-out`}
          style={{ width: `${percentage}%` }}
        />
      </div>
    </div>
  );
}
