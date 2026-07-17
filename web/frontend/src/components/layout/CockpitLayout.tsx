import { NavLink, Outlet } from 'react-router-dom'
import { Sun, Moon, BarChart2, Bot, BookOpen } from 'lucide-react'
import { useTheme } from '../../context/ThemeContext'

const navLinkClass = ({ isActive }: { isActive: boolean }) =>
  [
    'flex items-center gap-2.5 px-3 py-2 text-sm rounded-md transition-colors',
    isActive
      ? 'bg-accent/10 text-accent font-medium border-l-2 border-accent pl-[10px]'
      : 'text-muted hover:text-fg hover:bg-neutral-100 dark:hover:bg-neutral-800 border-l-2 border-transparent pl-[10px]',
  ].join(' ')

export default function CockpitLayout() {
  const { effectiveTheme, setTheme } = useTheme()

  return (
    <div className="flex h-screen">
      {/* Left sidebar */}
      <aside className="w-52 flex flex-col border-r border-border-neutral bg-surface shrink-0">
        {/* Brand */}
        <div className="px-4 py-4 border-b border-border-neutral shrink-0">
          <span className="text-sm font-semibold text-fg">TradingAgents</span>
        </div>

        {/* Vertical nav */}
        <nav className="flex flex-col gap-0.5 p-2 flex-1 overflow-y-auto">
          <NavLink to="/" end className={navLinkClass}>
            <BarChart2 size={15} className="shrink-0" />
            <span>Portfolio</span>
          </NavLink>
          <NavLink to="/tradingagents" className={navLinkClass}>
            <Bot size={15} className="shrink-0" />
            <span>TradingAgents</span>
          </NavLink>
          <NavLink to="/digest" className={navLinkClass}>
            <BookOpen size={15} className="shrink-0" />
            <span className="leading-tight">Information &amp; Analyst Digest</span>
          </NavLink>
        </nav>

        {/* Theme toggle at bottom */}
        <div className="p-3 border-t border-border-neutral shrink-0">
          <button
            onClick={() => setTheme(effectiveTheme === 'dark' ? 'light' : 'dark')}
            aria-label="Toggle theme"
            className="flex items-center gap-2 w-full px-3 py-2 text-sm rounded-md text-muted hover:text-fg hover:bg-neutral-100 dark:hover:bg-neutral-800 transition-colors"
          >
            {effectiveTheme === 'dark' ? <Sun size={15} /> : <Moon size={15} />}
            <span>{effectiveTheme === 'dark' ? 'Light mode' : 'Dark mode'}</span>
          </button>
        </div>
      </aside>

      {/* Main content */}
      <div className="flex-1 min-h-0 min-w-0 overflow-hidden">
        <Outlet />
      </div>
    </div>
  )
}
