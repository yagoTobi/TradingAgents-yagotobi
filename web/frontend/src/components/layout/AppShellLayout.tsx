import { forwardRef } from 'react'
import type { LinkProps } from 'react-router-dom'
import { Link, Outlet, useLocation } from 'react-router-dom'
import { BarChart2, BookOpen, Bot, Moon, Sun, TrendingUp } from 'lucide-react'
import { AppShell } from '@astryxdesign/core/AppShell'
import { Button } from '@astryxdesign/core/Button'
import { Icon } from '@astryxdesign/core/Icon'
import { NavIcon } from '@astryxdesign/core/NavIcon'
import { SideNav, SideNavHeading, SideNavItem, SideNavSection } from '@astryxdesign/core/SideNav'
import { useThemePreference } from '../../context/ThemeContext'

type RouterSideNavLinkProps = Omit<LinkProps, 'to'> & {
  readonly href: string
}

const RouterSideNavLink = forwardRef<HTMLAnchorElement, RouterSideNavLinkProps>(
  ({ href, ...props }, ref) => <Link ref={ref} to={href} {...props} />,
)
RouterSideNavLink.displayName = 'RouterSideNavLink'

function isActiveRoute(pathname: string, route: '/' | '/tradingagents' | '/digest'): boolean {
  if (route === '/') return pathname === '/' || pathname.startsWith('/portfolio')
  if (route === '/tradingagents') return pathname.startsWith('/tradingagents')
  return pathname.startsWith('/digest')
}

export default function AppShellLayout() {
  const { effectiveTheme, setTheme } = useThemePreference()
  const { pathname } = useLocation()
  const nextTheme = effectiveTheme === 'dark' ? 'light' : 'dark'

  return (
    <AppShell
      height="fill"
      variant="section"
      contentPadding={0}
      sideNav={
        <SideNav
          collapsible={{ buttonLabel: 'Collapse navigation' }}
          resizable={{ defaultWidth: 224, minWidth: 192, maxWidth: 320 }}
          header={
            <SideNavHeading
              as={RouterSideNavLink}
              heading="TradingAgents"
              headingHref="/"
              icon={<NavIcon icon={<Icon icon={TrendingUp} size="sm" />} />}
            />
          }
          footer={
            <Button
              label="Toggle theme"
              variant="ghost"
              size="sm"
              icon={<Icon icon={effectiveTheme === 'dark' ? Sun : Moon} size="sm" />}
              onClick={() => setTheme(nextTheme)}
            >
              {effectiveTheme === 'dark' ? 'Light mode' : 'Dark mode'}
            </Button>
          }
        >
          <SideNavSection title="Primary navigation" isHeaderHidden>
            <SideNavItem
              as={RouterSideNavLink}
              href="/"
              label="Portfolio"
              icon={BarChart2}
              selectedIcon={BarChart2}
              isSelected={isActiveRoute(pathname, '/')}
            />
            <SideNavItem
              as={RouterSideNavLink}
              href="/tradingagents"
              label="TradingAgents"
              icon={Bot}
              selectedIcon={Bot}
              isSelected={isActiveRoute(pathname, '/tradingagents')}
            />
            <SideNavItem
              as={RouterSideNavLink}
              href="/digest"
              label="Analyst Digest"
              icon={BookOpen}
              selectedIcon={BookOpen}
              isSelected={isActiveRoute(pathname, '/digest')}
              collapsible
            >
              <SideNavItem
                as={RouterSideNavLink}
                href="/digest/sven-carlin"
                label="Sven Carlin Research"
                isSelected={pathname === '/digest/sven-carlin'}
              />
            </SideNavItem>
          </SideNavSection>
        </SideNav>
      }
    >
      <Outlet />
    </AppShell>
  )
}
