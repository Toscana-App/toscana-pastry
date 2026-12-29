import { describe, expect, it, vi } from "vitest"
import { screen, within } from "@testing-library/react"
import { renderWithProviders } from "@/test-utils"
import { checkAccessibility } from "../../../vitest.accessibility.setup"
import { HERO_ATTRIBUTES, HERO_IMAGE, HeroSection } from "./hero_section"

vi.mock("@/contexts/AuthContext", () => ({
  useAuth: () => ({
    user: { id: "u-1", email: "cliente@test", role: "customer" },
    isAuthenticated: true,
    logout: vi.fn(),
  }),
}));

vi.mock("@/router/navigation", () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), back: vi.fn(), forward: vi.fn(), refresh: vi.fn(), prefetch: vi.fn() }),
  useParams: () => ({}),
  usePathname: () => "/",
  useSearchParams: () => new URLSearchParams(),
  Link: ({ href, children, ...rest }: { href: string; children: React.ReactNode; [key: string]: unknown }) => <a href={href} {...rest}>{children}</a>,
}));

describe("HeroSection", () => {
  it("opens the portal with a single level-1 heading", () => {
    renderWithProviders(<HeroSection />)

    const heading = screen.getByRole("heading", { level: 1 })
    expect(heading).toHaveTextContent("Con harina de almendras,")
    expect(heading).toHaveTextContent("sanos y ricos.")
  })

  it("explains how ordering works in the subtitle", () => {
    renderWithProviders(<HeroSection />)

    expect(
      screen.getByText("Elegí del catálogo con los precios de tu lista, armá tu pedido y seguilo hasta que llega."),
    ).toBeInTheDocument()
  })

  it("points its primary action at the catalog below and offers orders as a second button", () => {
    renderWithProviders(<HeroSection />)

    expect(screen.getByRole("link", { name: /ver el catálogo/i })).toHaveAttribute("href", "#catalogo")
    expect(screen.getByRole("link", { name: /mis pedidos/i })).toHaveAttribute("href", "/my-orders")
    expect(screen.queryByText(/ya pediste/i)).not.toBeInTheDocument()
  })

  it("introduces the heading with the brand badge, its dot hidden from assistive tech", () => {
    const { container } = renderWithProviders(<HeroSection />)

    const badge = screen.getByText("Horneando momentos")
    const dot = badge.querySelector("[aria-hidden='true']")
    expect(dot).not.toBeNull()
    expect(container.querySelectorAll("h1")).toHaveLength(1)
  })

  it("shows the HERO_MAIN image as an eager, decorative full-cover image", () => {
    const { container } = renderWithProviders(<HeroSection />)

    const frame = screen.getByTestId("hero-image-frame")
    const image = frame.querySelector("img")
    expect(image).not.toBeNull()
    expect(image).toHaveAttribute("alt", HERO_IMAGE.alt)
    expect(decodeURIComponent(image?.getAttribute("src") ?? "")).toContain(HERO_IMAGE.src)
    // `sizes` is not asserted: Next.js serves the SVG placeholder unoptimized, without srcset, and drops it.
    expect(image).not.toHaveAttribute("loading", "lazy")
    expect(container.querySelectorAll("img")).toHaveLength(1)
  })

  it("draws the accent layer behind the image as decoration only", () => {
    renderWithProviders(<HeroSection />)

    expect(screen.getByTestId("hero-image-accent")).toHaveAttribute("aria-hidden", "true")
  })

  it("includes its own navbar row with the product search bar", () => {
    renderWithProviders(<HeroSection />)

    const search = screen.getByRole("search")
    expect(within(search).getByRole("searchbox", { name: /buscar productos/i })).toBeInTheDocument()
    expect(within(search).getByRole("button", { name: "Buscar" })).toBeInTheDocument()
  })

  it("keeps the Buscar button outside the input, to its right", () => {
    renderWithProviders(<HeroSection />)

    const search = screen.getByRole("search")
    const input = within(search).getByRole("searchbox", { name: /buscar productos/i })
    const button = within(search).getByRole("button", { name: "Buscar" })
    const inputGroup = input.parentElement
    expect(inputGroup?.contains(button)).toBe(false)
    expect(button.parentElement?.contains(inputGroup)).toBe(true)
  })

  it("lists every product attribute with its status in the ledger panel", () => {
    renderWithProviders(<HeroSection />)

    const list = screen.getByRole("list", { name: /etiquetas del catálogo/i })
    const rows = within(list).getAllByRole("listitem")
    expect(rows).toHaveLength(HERO_ATTRIBUTES.length)
    HERO_ATTRIBUTES.forEach(({ label, status }, index) => {
      expect(rows[index]).toHaveTextContent(label.replace(/ /g, " "))
      expect(rows[index]).toHaveTextContent(status.replace(/ /g, " "))
    })
  })

  it("gives every attribute a decorative icon from the sprite", () => {
    renderWithProviders(<HeroSection />)

    const list = screen.getByRole("list", { name: /etiquetas del catálogo/i })
    const icons = list.querySelectorAll("svg[data-icon]")
    expect(icons).toHaveLength(HERO_ATTRIBUTES.length)
    HERO_ATTRIBUTES.forEach(({ icon }, index) => {
      expect(icons[index]).toHaveAttribute("data-icon", icon)
      expect(icons[index].querySelector("use")).toHaveAttribute("href", `#${icon}`)
      expect(icons[index].closest("[aria-hidden='true']")).not.toBeNull()
    })
  })

  it("has no accessibility violations (real axe run)", async () => {
    const { container } = renderWithProviders(<HeroSection />)

    const section = screen.getByRole("region", { name: /harina de almendras/i })
    expect(section).toHaveAttribute("aria-labelledby", "hero-title")
    const results = await checkAccessibility(container)
    expect(results.violations).toEqual([])
  })
  it("does not claim or imply the products are gluten-free, since Toscana is not certified", () => {
    const { container } = renderWithProviders(<HeroSection />)

    expect(container).not.toHaveTextContent(/sin gluten|sin tacc|gluten[ -]?free|100\s?%|en lugar de(l)? trigo/i)
    expect(container).toHaveTextContent(/harina de almendras/i)
  })
})
