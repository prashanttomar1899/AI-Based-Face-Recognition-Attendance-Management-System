import React from 'react';

export default function StatCard({ title, value, subtitle, icon: Icon, accent = 'blue' }) {
  const accentMap = {
    blue: {
      iconBox: 'bg-blue-50 text-blue-600 border-blue-100',
      bar: 'bg-blue-600',
    },
    indigo: {
      iconBox: 'bg-indigo-50 text-indigo-600 border-indigo-100',
      bar: 'bg-indigo-600',
    },
    emerald: {
      iconBox: 'bg-emerald-50 text-emerald-600 border-emerald-100',
      bar: 'bg-emerald-600',
    },
    amber: {
      iconBox: 'bg-amber-50 text-amber-600 border-amber-100',
      bar: 'bg-amber-500',
    },
    rose: {
      iconBox: 'bg-rose-50 text-rose-600 border-rose-100',
      bar: 'bg-rose-600',
    },
    slate: {
      iconBox: 'bg-slate-100 text-slate-700 border-slate-200',
      bar: 'bg-slate-600',
    },
  };

  const theme = accentMap[accent] || accentMap.blue;

  return (
    <div className="group relative bg-white rounded-2xl border border-slate-200/80 p-5 shadow-card hover:shadow-card-hover hover:border-slate-300/80 transition-all duration-200 overflow-hidden">
      <div className={`absolute top-0 left-0 right-0 h-0.5 ${theme.bar} opacity-75`} />
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-500 truncate">
            {title}
          </p>
          <p className="mt-2 font-display text-3xl font-bold text-slate-900 tracking-tight">
            {value}
          </p>
          {subtitle && (
            <p className="mt-1.5 text-xs text-slate-500 truncate" title={subtitle}>
              {subtitle}
            </p>
          )}
        </div>
        {Icon && (
          <div
            className={`p-2.5 rounded-xl border shrink-0 group-hover:scale-105 transition-transform duration-200 ${theme.iconBox}`}
          >
            <Icon className="w-5 h-5" />
          </div>
        )}
      </div>
    </div>
  );
}
