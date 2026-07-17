import { NavLink, Outlet } from 'react-router-dom'
import { Sun, Moon, BarChart2, Bot, BookOpen } from 'lucide-react'
import { useTheme } from '../../context/ThemeContext'

const navLinkClass = ({ isActive }: { isActive: boolean }) =>
  [
    'flex items-center gap-1.5 px-3 py-1.5 text-sm rounded transition-colors',
    isActive
      ? 'text-accent font-medium border-b-2 border-accent'
      : 'text-muted hover:text-fg',
  ].join(' ')

export default function CockpitLayout() {
  const { effectiveTheme, setTheme } = useTheme()

  return (
    <div className="flex flex-col h-screen">
      <nav className="flex items-center h-12 px-4 border-b border-border-neutral bg-surface shrink-0 gap-6">
        {/* Brand */}
        <span className="text-sm font-semibold text-fg shrink-0">TradingAgents</span>

        {/* Tabs — left aligned */}
        <div className="flex items-center gap-1">
          <NavLink to="/" end className={navLinkClass}>
            <BarChart2 size={14} />
            Portfolio
          </NavLink>
          <NavLink to="/tradingagents" className={navLinkClass}>
            <Bot size={14} />
            TradingAgents
          </NavLink>
          <NavLink to="/digest" className={navLinkClass}>
            <BookOpen size={14} />
            Information &amp; Analyst Digest
          </NavLink>
        </div>

        {/* Spacer */}
        <div className="flex-1" />

        {/* Theme toggle */}
        <button
          onClick={() => setTheme(effectiveTheme === 'dark' ? 'light' : 'dark')}
          aria-label="Toggle theme"
          className="w-8 h-8 flex items-center justify-center rounded hover:bg-neutral-100 dark:hover:bg-neutral-800 transition-colors text-muted hover:text-fg"
        >
          {effectiveTheme === 'dark' ? <Sun size={16} /> : <Moon size={16} />}
        </button>
      </nav>

      <div className="flex-1 min-h-0">
        <Outlet />
      </div>
    </div>
  )
}
