"use client"

import { IconButton } from "@chakra-ui/react"
import { createContext, useCallback, useContext, useEffect, useState, useSyncExternalStore } from "react"

type ColorMode = "light" | "dark"
type Theme = ColorMode | "system"

// Same key next-themes used, so saved preferences survive the migration.
const STORAGE_KEY = "theme"
const DARK_QUERY = "(prefers-color-scheme: dark)"

const ColorModeContext = createContext<{ colorMode: ColorMode; setColorMode: (mode: Theme) => void }>({
  colorMode: "light",
  setColorMode: () => {},
})

function readStoredTheme(): Theme {
  const stored = window.localStorage.getItem(STORAGE_KEY)
  return stored === "light" || stored === "dark" ? stored : "system"
}

function subscribeToSystemMode(onChange: () => void) {
  const media = window.matchMedia(DARK_QUERY)
  media.addEventListener("change", onChange)
  return () => media.removeEventListener("change", onChange)
}

function systemPrefersDark() {
  return window.matchMedia(DARK_QUERY).matches
}

export function ColorModeProvider({ children }: { children: React.ReactNode }) {
  const [theme, setTheme] = useState<Theme>(readStoredTheme)
  const prefersDark = useSyncExternalStore(subscribeToSystemMode, systemPrefersDark)
  const colorMode: ColorMode = theme === "system" ? (prefersDark ? "dark" : "light") : theme

  const setColorMode = useCallback((next: Theme) => {
    window.localStorage.setItem(STORAGE_KEY, next)
    setTheme(next)
  }, [])

  useEffect(() => {
    document.documentElement.classList.toggle("dark", colorMode === "dark")
    document.documentElement.classList.toggle("light", colorMode === "light")
    document.documentElement.style.colorScheme = colorMode
  }, [colorMode])

  return <ColorModeContext.Provider value={{ colorMode, setColorMode }}>{children}</ColorModeContext.Provider>
}

export function useColorMode() {
  return useContext(ColorModeContext)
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
      <path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M6.34 17.66l-1.41 1.41M19.07 4.93l-1.41 1.41" />
    </svg>
  )
}

function MoonIcon() {
  return (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z" />
    </svg>
  )
}
