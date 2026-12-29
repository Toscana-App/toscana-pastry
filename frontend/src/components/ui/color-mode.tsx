"use client"

import { IconButton } from "@chakra-ui/react"
import { createContext, useCallback, useContext, useEffect, useState } from "react"

type Theme = "light" | "dark" | "system"

const ThemeContext = createContext<{ theme: Theme; setTheme: (theme: Theme) => void }>({
  theme: "system",
  setTheme: () => {},
})

export function useTheme() {
  return useContext(ThemeContext)
}

function resolveTheme(theme: Theme): "light" | "dark" {
  if (theme !== "system") return theme
  return typeof window !== "undefined" && window.matchMedia("(prefers-color-scheme: dark)").matches
    ? "dark"
    : "light"
}

export function ColorModeProvider({ children }: { children: React.ReactNode }) {
  const [theme, setThemeState] = useState<Theme>("system")

  useEffect(() => {
    const stored = window.localStorage.getItem("chakra-ui-color-mode")
    if (stored === "light" || stored === "dark" || stored === "system") setThemeState(stored)
  }, [])

  const setTheme = useCallback((next: Theme) => {
    window.localStorage.setItem("chakra-ui-color-mode", next)
    setThemeState(next)
  }, [])

  useEffect(() => {
    document.documentElement.classList.toggle("dark", resolveTheme(theme) === "dark")
  }, [theme])

  return <ThemeContext.Provider value={{ theme, setTheme }}>{children}</ThemeContext.Provider>
}

export function useColorMode() {
  const { theme, setTheme } = useTheme()
  const [mounted, setMounted] = useState(false)
  useEffect(() => setMounted(true), [])
  const colorMode = mounted ? resolveTheme(theme) : undefined
  return { colorMode, setColorMode: setTheme }
}

export function ColorModeButton() {
  const { colorMode, setColorMode } = useColorMode()
  const isDark = colorMode === "dark"

  return (
    <IconButton
      variant="ghost"
      size="sm"
      aria-label={isDark ? "Activar modo claro" : "Activar modo oscuro"}
      onClick={() => setColorMode(isDark ? "light" : "dark")}
      visibility={colorMode ? "visible" : "hidden"}
    >
      {isDark ? <SunIcon /> : <MoonIcon />}
    </IconButton>
  )
}

function SunIcon() {
  return (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <circle cx="12" cy="12" r="4" />
      <path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M6.34 17.66l1.41 1.41M19.07 4.93l1.41 1.41" />
    </svg>
  )
}

function MoonIcon() {
  return (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21.12 12.79z" />
    </svg>
  )
}
