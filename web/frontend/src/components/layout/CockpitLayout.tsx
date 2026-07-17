import { NavLink, Outlet } from 'react-router-dom'
import { useTheme } from '../../context/ThemeContext'

const navLinkClass = ({ isActive }: { isActive: boolean }) =>
  [
    'px-3 py-1.5 text-sm rounded transition-colors',
    isActive
      ? 'text-accent font-medium border-b-2 border-accent'
      : 'text-muted hover:text-fg',
  ].join(' ')

export default function CockpitLayout() {
  const { effectiveTheme, setTheme } = useTheme()

  return (
    <div className="flex flex-col h-screen">
      {/* Nav bar */}
      <nav className="flex items-center justify-between h-12 px-4 border-b border-border-neutral bg-surface shrink-0">
        {/* Left: brand */}
        <span className="text-sm font-semibold text-fg">TradingAgents</span>

        {/* Center: tabs */}
        <div className="flex items-center gap-1">
          <NavLink to="/" end className={navLinkClass}>
            Portfolio
          </NavLink>
          <NavLink to="/tradingagents" className={navLinkClass}>
            TradingAgents
          </NavLink>
          <NavLink to="/digest" className={navLinkClass}>
            Information &amp; Analyst Digest
          </NavLink>
        </div>

        {/* Right: theme toggle */}
        <button
          onClick={() => setTheme(effectiveTheme === 'dark' ? 'light' : 'dark')}
          aria-label="Toggle theme"
          className="w-8 h-8 flex items-center justify-center rounded hover:bg-neutral-100 dark:hover:bg-neutral-800 transition-colors text-base"
        >
          {effectiveTheme === 'dark' ? '☀️' : '🌙'}
        </button>
      </nav>

      {/* Content */}
      <div className="flex-1 min-h-0">
        <Outlet />
      </div>
    </div>
  )
}
