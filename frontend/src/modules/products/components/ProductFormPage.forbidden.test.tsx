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
  variants: [] as { id: string; name: string; available: boolean; extras: [] }[],
};

function renderEdit(detail: Partial<typeof DETAIL> = {}) {
  mocks.getDetail.mockResolvedValue({ ...DETAIL, ...detail });
  return renderWithProviders(<ProductFormPage mode="edit" productId="p1" />);
}

describe("ProductFormPage: no Sin TACC claims", () => {
  beforeEach(() => {
    mocks.getDetail.mockReset();
    mocks.update.mockReset();
    mocks.push.mockReset();
  });

  it.each([
    [/Nombre/, "Torta Sin TACC", FORBIDDEN_NAME_MESSAGE],
    [/Categoría/, "Apto celíacos", FORBIDDEN_CATEGORY_MESSAGE],
    [/Descripción/, "Húmedo y s/gluten", FORBIDDEN_DESCRIPTION_MESSAGE],
  ])("refuses %s before saving", async (label, value, message) => {
    const user = userEvent.setup();
    renderEdit();

    const field = await screen.findByRole("textbox", { name: label });
    await user.clear(field);
    await user.type(field, value);
    await user.click(screen.getByRole("button", { name: "Guardar producto" }));

    expect(await screen.findByText(message)).toBeInTheDocument();
    expect(field).toHaveAttribute("aria-invalid", "true");
    expect(mocks.update).not.toHaveBeenCalled();
  });

  it("refuses a Sin TACC tag loaded before the rule", async () => {
    const user = userEvent.setup();
    renderEdit({ tags: ["vegano", "Sin TACC"] });

    await user.click(await screen.findByRole("button", { name: "Guardar producto" }));

    expect(await screen.findByText(FORBIDDEN_TAG_MESSAGE)).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Información" })).toHaveAttribute("aria-selected", "true");
    expect(mocks.update).not.toHaveBeenCalled();
  });

  it("opens the flavors tab for a Sin gluten flavor", async () => {
    const user = userEvent.setup();
    renderEdit({
      variants: [{ id: "v1", name: "Chocolate sin gluten", available: true, extras: [] }],
    });

    await user.click(await screen.findByRole("button", { name: "Guardar producto" }));

    expect(await screen.findByText(new RegExp(FORBIDDEN_VARIANT_NAME_MESSAGE))).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Sabores" })).toHaveAttribute("aria-selected", "true");
    expect(mocks.update).not.toHaveBeenCalled();
  });

  it("lets a warning through", async () => {
    mocks.update.mockResolvedValueOnce({});
    const user = userEvent.setup();
    renderEdit({ description: "Contiene gluten, no apto celíacos.", tags: ["No apto celíacos"] });

    await user.click(await screen.findByRole("button", { name: "Guardar producto" }));

    expect(mocks.update).toHaveBeenCalledOnce();
  });

  it("shows the server's message when it still refuses", async () => {
    mocks.update.mockRejectedValueOnce(
      new ApiError(422, FORBIDDEN_CATEGORY_MESSAGE, { detail: FORBIDDEN_CATEGORY_MESSAGE }),
    );
    const user = userEvent.setup();
    renderEdit();

    await user.click(await screen.findByRole("button", { name: "Guardar producto" }));

    expect(await screen.findByText(FORBIDDEN_CATEGORY_MESSAGE)).toBeInTheDocument();
    expect(mocks.push).not.toHaveBeenCalled();
  });
});
