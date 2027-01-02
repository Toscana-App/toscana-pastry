import { beforeEach, describe, expect, it, vi } from "vitest";
import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { renderWithProviders } from "@/test-utils";
import { ApiError } from "@/lib/api";
import {
  FORBIDDEN_CATEGORY_MESSAGE,
  FORBIDDEN_DESCRIPTION_MESSAGE,
  FORBIDDEN_NAME_MESSAGE,
  FORBIDDEN_TAG_MESSAGE,
  FORBIDDEN_VARIANT_NAME_MESSAGE,
} from "../forbidden-text";
import { ProductFormPage } from "./ProductFormPage";

const mocks = vi.hoisted(() => ({
  getDetail: vi.fn(),
  update: vi.fn(),
  push: vi.fn(),
}));

vi.mock("@/router/navigation", () => ({
  useRouter: () => ({ push: mocks.push, replace: vi.fn(), back: vi.fn(), forward: vi.fn(), refresh: vi.fn(), prefetch: vi.fn() }),
  useParams: () => ({}),
  usePathname: () => "/",
  useSearchParams: () => new URLSearchParams(),
  Link: ({ href, children, ...rest }: { href: string; children: React.ReactNode; [key: string]: unknown }) => <a href={href} {...rest}>{children}</a>,
}));

vi.mock("../service", () => ({
  productsService: { getDetail: mocks.getDetail, update: mocks.update, create: vi.fn() },
}));

vi.mock("../hooks/useAllIngredients", () => ({
  useAllIngredients: () => ({
    ingredients: [{ id: "flour", name: "Harina de almendras", unit: "kg", price_per_unit: 1000 }],
    loading: false,
    error: null,
  }),
}));

vi.mock("../hooks/useCostPreview", () => ({
  useCostPreview: () => ({ breakdown: null, error: null, loading: false }),
}));

vi.mock("../hooks/useVariantNames", () => ({ useVariantNames: () => [] }));

vi.mock("../hooks/useProductDraft", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../hooks/useProductDraft")>()),
  useProductDraft: () => ({ draftRestored: false, clearDraft: vi.fn(), discardDraft: vi.fn() }),
}));

const DETAIL = {
  id: "p1",
  name: "Budín",
  category: "Budines",
  description: "",
  prep_time_min: 30,
  servings: 8,
  difficulty: "simple",
  available: false,
  tags: ["vegano"],
  recipe: [{ ingredient_id: "flour", qty: "1", unit: "kg" }],
  variants: [],
};

function reject(message: string) {
  mocks.update.mockRejectedValueOnce(new ApiError(422, message, { detail: message }));
}

describe("ProductFormPage: Sin TACC refused by the server", () => {
  beforeEach(() => {
    mocks.getDetail.mockReset();
    mocks.update.mockReset();
    mocks.push.mockReset();
    mocks.getDetail.mockResolvedValue(DETAIL);
  });

  it("shows the tags message on the tags field", async () => {
    reject(FORBIDDEN_TAG_MESSAGE);
    const user = userEvent.setup();
    renderWithProviders(<ProductFormPage mode="edit" productId="p1" />);

    await user.click(await screen.findByRole("button", { name: "Guardar producto" }));

    expect(await screen.findByText(FORBIDDEN_TAG_MESSAGE)).toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: "Nuevo tag" })).toHaveAttribute("aria-invalid", "true");
    expect(screen.getByRole("tab", { name: "Información" })).toHaveAttribute("aria-selected", "true");
    expect(mocks.push).not.toHaveBeenCalled();
  });

  it("shows the category message on the category field", async () => {
    reject(FORBIDDEN_CATEGORY_MESSAGE);
    const user = userEvent.setup();
    renderWithProviders(<ProductFormPage mode="edit" productId="p1" />);

    await user.click(await screen.findByRole("button", { name: "Guardar producto" }));

    expect(await screen.findByText(FORBIDDEN_CATEGORY_MESSAGE)).toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: /Categoría/ })).toHaveAttribute("aria-invalid", "true");
  });

  it.each([
    [FORBIDDEN_NAME_MESSAGE, /Nombre/],
    [FORBIDDEN_DESCRIPTION_MESSAGE, /Descripción/],
  ])("shows %s on its field", async (message, label) => {
    reject(message);
    const user = userEvent.setup();
    renderWithProviders(<ProductFormPage mode="edit" productId="p1" />);

    await user.click(await screen.findByRole("button", { name: "Guardar producto" }));

    expect(await screen.findByText(message)).toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: label })).toHaveAttribute("aria-invalid", "true");
  });

  it("opens the flavors tab with the flavor message", async () => {
    reject(FORBIDDEN_VARIANT_NAME_MESSAGE);
    const user = userEvent.setup();
    renderWithProviders(<ProductFormPage mode="edit" productId="p1" />);

    await user.click(await screen.findByRole("button", { name: "Guardar producto" }));

    expect(await screen.findByText(FORBIDDEN_VARIANT_NAME_MESSAGE)).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Sabores" })).toHaveAttribute("aria-selected", "true");
  });

  it("keeps any other error as the general message", async () => {
    mocks.update.mockRejectedValueOnce(new ApiError(422, "Insumo desconocido", { detail: "Insumo desconocido" }));
    const user = userEvent.setup();
    renderWithProviders(<ProductFormPage mode="edit" productId="p1" />);

    await user.click(await screen.findByRole("button", { name: "Guardar producto" }));

    expect(await screen.findByText("Insumo desconocido")).toBeInTheDocument();
  });
});
