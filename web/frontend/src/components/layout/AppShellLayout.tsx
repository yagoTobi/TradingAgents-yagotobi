import { forwardRef, useState } from 'react'
import type { LinkProps } from 'react-router-dom'
import { Link, Outlet, useLocation } from 'react-router-dom'
import { BarChart2, BookOpen, Bot, Moon, Sun, TrendingUp } from 'lucide-react'
import { AppShell } from '@astryxdesign/core/AppShell'
import { Button } from '@astryxdesign/core/Button'
import { Icon } from '@astryxdesign/core/Icon'
import { NavIcon } from '@astryxdesign/core/NavIcon'
import { SideNav, SideNavCollapseButton, SideNavHeading, SideNavItem, SideNavSection } from '@astryxdesign/core/SideNav'
import { useThemePreference } from '../../context/ThemeContext'

type RouterSideNavLinkProps = Omit<LinkProps, 'to'> & {
  readonly href: string
}

const RouterSideNavLink = forwardRef<HTMLAnchorElement, RouterSideNavLinkProps>(
  ({ href, ...props }, ref) => <Link ref={ref} to={href} {...props} />,
)
RouterSideNavLink.displayName = 'RouterSideNavLink'

function isActiveRoute(pathname: string, route: '/' | '/tradingagents' | '/digest'): boolean {
  if (route === '/') {
    return pathname === '/' || pathname.startsWith('/portfolio/instrument')
  }
  if (route === '/tradingagents') return pathname.startsWith('/tradingagents')
  return pathname.startsWith('/digest') || pathname.startsWith('/sven-carlin')
}

export default function AppShellLayout() {
  const { effectiveTheme, setTheme } = useThemePreference()
  const { pathname } = useLocation()
  const nextTheme = effectiveTheme === 'dark' ? 'light' : 'dark'
  const [isCollapsed, setIsCollapsed] = useState(false)

  return (
    <AppShell
      height="fill"
      variant="section"
      contentPadding={0}
      style={{ overflow: 'hidden' }}
      data-testid="app-shell"
      sideNav={
        <SideNav
          collapsible={{ hasButton: false, isCollapsed, onCollapsedChange: setIsCollapsed }}
          header={
            <SideNavHeading
              as={RouterSideNavLink}
              heading="TradingAgents"
              headingHref="/"
              icon={<NavIcon icon={<Icon icon={TrendingUp} size="sm" />} />}
            />
          }
          footerIcons={
            <>
              <Button
                label="Toggle theme"
                variant="ghost"
                size="sm"
                icon={<Icon icon={effectiveTheme === 'dark' ? Sun : Moon} size="sm" />}
                onClick={() => setTheme(nextTheme)}
                isIconOnly={isCollapsed}
              >
                {isCollapsed ? undefined : effectiveTheme === 'dark' ? 'Light mode' : 'Dark mode'}
              </Button>
              <SideNavCollapseButton />
            </>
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
              href="/portfolio/analytics/overview"
              label="Analytics"
              isSelected={pathname.startsWith('/portfolio/analytics')}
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
                href="/sven-carlin/research"
                label="Sven Carlin Research"
                isSelected={pathname.startsWith('/sven-carlin')}
              />
              <SideNavItem
                as={RouterSideNavLink}
                href="/digest/superinvestors"
                label="Superinvestor Signals"
                isSelected={pathname === '/digest/superinvestors'}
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
