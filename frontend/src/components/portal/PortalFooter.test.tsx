import { describe, expect, it, vi } from "vitest"
import { renderWithProviders } from "@/test-utils"
import { PortalFooter } from "./PortalFooter"

vi.mock("@/router/navigation", () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), back: vi.fn(), forward: vi.fn(), refresh: vi.fn(), prefetch: vi.fn() }),
  useParams: () => ({}),
  usePathname: () => "/",
  useSearchParams: () => new URLSearchParams(),
  Link: ({ href, children, ...rest }: { href: string; children: React.ReactNode; [key: string]: unknown }) => <a href={href} {...rest}>{children}</a>,
}))


describe("PortalFooter", () => {
  it("does not claim the products are gluten-free, since Toscana is not certified", () => {
    const { container } = renderWithProviders(<PortalFooter />)

    expect(container).not.toHaveTextContent(/sin gluten|sin tacc|gluten[ -]?free/i)
    expect(container).toHaveTextContent(/harina de almendras/i)
  })
})
