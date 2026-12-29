import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it, vi } from "vitest";
import { screen } from "@testing-library/react";
import { renderWithProviders } from "@/test-utils";
import { ProductImage } from "./ProductImage";

vi.mock("@/router/navigation", () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), back: vi.fn(), forward: vi.fn(), refresh: vi.fn(), prefetch: vi.fn() }),
  useParams: () => ({}),
  usePathname: () => "/",
  useSearchParams: () => new URLSearchParams(),
  Link: ({ href, children, ...rest }: { href: string; children: React.ReactNode; [key: string]: unknown }) => <a href={href} {...rest}>{children}</a>,
}))


const SRC = "https://img.example.com/media/products/p1/0123456789abcdef.webp";

describe("ProductImage", () => {
  it("renders an optimized, lazy next/image with the given alt and sizes", () => {
    renderWithProviders(
      <ProductImage
        src={SRC}
        alt="Imagen de Alfajor"
        sizes="40px"
        width={40}
        height={40}
        fallback={<span>sin foto</span>}
      />,
    );

    const img = screen.getByRole("img", { name: "Imagen de Alfajor" });
    expect(img).toHaveAttribute("sizes", "40px");
    expect(img).toHaveAttribute("loading", "lazy");
    expect(img.getAttribute("src")).toBe(SRC);
    expect(screen.queryByText("sin foto")).not.toBeInTheDocument();
  });

  it("loads eagerly with high fetch priority when it is the page's main image", () => {
    renderWithProviders(
      <ProductImage
        src={SRC}
        alt="Imagen de Alfajor"
        sizes="352px"
        width={352}
        height={352}
        eager
        fallback={null}
      />,
    );

    const img = screen.getByRole("img", { name: "Imagen de Alfajor" });
    expect(img).toHaveAttribute("loading", "eager");
    expect(img).toHaveAttribute("fetchpriority", "high");
  });

  it("does not use the deprecated priority prop", () => {
    const source = readFileSync(
      join(process.cwd(), "src/components/media/ProductImage.tsx"),
      "utf8",
    );

    expect(source).not.toMatch(/<NextImage[^>]*\bpriority\b/);
  });

  it("supports fill for containers that set the size", () => {
    renderWithProviders(
      <ProductImage
        src={SRC}
        alt="Imagen de Alfajor"
        sizes="100vw"
        fill
        fallback={null}
      />,
    );

    const img = screen.getByRole("img", { name: "Imagen de Alfajor" });
    expect(img.getAttribute("style")).toContain("width: 100%");
    expect(img.getAttribute("style")).toContain("height: 100%");
    expect(img.getAttribute("style")).toContain("object-fit: cover");
  });

  it("shows the blur placeholder while loading when one is given", () => {
    const blur = "data:image/webp;base64,UklGRiIAAABXRUJQVlA4IBYAAAAwAQCdASoBAAEADsD";
    renderWithProviders(
      <ProductImage
        src={SRC}
        alt="Imagen de Alfajor"
        sizes="40px"
        width={40}
        height={40}
        placeholder={blur}
        fallback={null}
      />,
    );

    const style = screen.getByRole("img", { name: "Imagen de Alfajor" }).getAttribute("style") ?? "";
    expect(style).toContain("background-image");
    expect(style).toContain("UklGRiIAAABXRUJQVlA4IBYAAAAwAQCdASoBAAEADsD");
  });

  it("shows no placeholder when there is none", () => {
    renderWithProviders(
      <ProductImage
        src={SRC}
        alt="Imagen de Alfajor"
        sizes="40px"
        width={40}
        height={40}
        placeholder={null}
        fallback={null}
      />,
    );

    const style = screen.getByRole("img", { name: "Imagen de Alfajor" }).getAttribute("style") ?? "";
    expect(style).not.toContain("background-image");
  });

  it.each([
    ["an SVG data URL", "data:image/svg+xml;base64,PHN2Zz48L3N2Zz4="],
    ["a remote URL", "https://evil.example/x.webp"],
    ["a value that breaks out of the CSS url()", 'data:image/webp;base64,AAAA"),url(https://evil.example/x'],
  ])("ignores %s as placeholder", (_label, value) => {
    renderWithProviders(
      <ProductImage
        src={SRC}
        alt="Imagen de Alfajor"
        sizes="40px"
        width={40}
        height={40}
        placeholder={value}
        fallback={null}
      />,
    );

    const style = screen.getByRole("img", { name: "Imagen de Alfajor" }).getAttribute("style") ?? "";
    expect(style).not.toContain("background-image");
  });

  it("renders the fallback and no image when there is no src", () => {
    renderWithProviders(
      <ProductImage
        src={null}
        alt="Imagen de Alfajor"
        sizes="40px"
        width={40}
        height={40}
        fallback={<span>sin foto</span>}
      />,
    );

    expect(screen.getByText("sin foto")).toBeInTheDocument();
    expect(screen.queryByRole("img")).not.toBeInTheDocument();
  });

  it("uses theme tokens only, with no hex colors or font families", () => {
    const source = readFileSync(
      join(process.cwd(), "src/components/media/ProductImage.tsx"),
      "utf8",
    );

    expect(source).not.toMatch(/#[0-9a-fA-F]{3,8}\b/);
    expect(source).not.toMatch(/fontFamily/);
  });
});
