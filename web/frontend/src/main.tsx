import React from 'react'
import ReactDOM from 'react-dom/client'
import App from './App'
import './index.css'
import { ThemeProvider, useTheme } from './context/ThemeContext'
import { Theme } from '@astryxdesign/core/theme'
import { neutralTheme } from '@astryxdesign/theme-neutral/built'

function AstryxThemedApp() {
  const { effectiveTheme } = useTheme()

  return (
    <Theme theme={neutralTheme} mode={effectiveTheme}>
      <React.StrictMode>
        <App />
      </React.StrictMode>
    </Theme>
  )
}

ReactDOM.createRoot(document.getElementById('root')!).render(
  <ThemeProvider>
    <AstryxThemedApp />
  </ThemeProvider>,
)
