import { describe, expect, it } from "vitest"
import { render } from "@testing-library/react"
import { IconSprite } from "./sprite"

const EXISTING_SYMBOLS = ["whatsapp", "cart", "user", "search"]
const HERO_SYMBOLS = ["leaf", "cake-slice"]
const COPY_SYMBOLS = ["copy", "check"]

describe("IconSprite", () => {
  it("keeps the symbols already in use", () => {
    const { container } = render(<IconSprite />)

    EXISTING_SYMBOLS.forEach((id) => {
      expect(container.querySelector(`symbol#${id}`)).not.toBeNull()
    })
  })

  it("adds the hero benefit icons as 24px stroke symbols that follow the text color", () => {
    const { container } = render(<IconSprite />)

    HERO_SYMBOLS.forEach((id) => {
      const symbol = container.querySelector(`symbol#${id}`)
      expect(symbol).not.toBeNull()
      expect(symbol).toHaveAttribute("viewBox", "0 0 24 24")
      expect(symbol).toHaveAttribute("stroke", "currentColor")
      expect(symbol).toHaveAttribute("fill", "none")
    })
  })

  it("adds the copy feedback icons as 24px stroke symbols that follow the text color", () => {
    const { container } = render(<IconSprite />)

    COPY_SYMBOLS.forEach((id) => {
      const symbol = container.querySelector(`symbol#${id}`)
      expect(symbol).not.toBeNull()
      expect(symbol).toHaveAttribute("viewBox", "0 0 24 24")
      expect(symbol).toHaveAttribute("stroke", "currentColor")
    })
  })
})
