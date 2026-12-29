import { describe, expect, it } from "vitest"
import { renderWithProviders } from "@/test-utils"
import { PortalFooter } from "./PortalFooter"

describe("PortalFooter", () => {
  it("does not claim the products are gluten-free, since Toscana is not certified", () => {
    const { container } = renderWithProviders(<PortalFooter />)

    expect(container).not.toHaveTextContent(/sin gluten|sin tacc|gluten[ -]?free/i)
    expect(container).toHaveTextContent(/harina de almendras/i)
  })
})
