import { act, fireEvent, screen, waitFor } from "@testing-library/react";
import {
  afterEach,
  beforeEach,
  describe,
  expect,
  it,
  vi,
} from "vitest";
import { renderWithProviders } from "@/test-utils";
import { ApiError } from "@/lib/api";
import { gooeyToast } from "goey-toast";
import LoginForm from "./LoginForm";

type GsiCallback = (response: { credential: string }) => void;

const h = vi.hoisted(() => ({
  initialize: vi.fn(),
  renderButton: vi.fn(),
  disableAutoSelect: vi.fn(),
  initOptions: null as Record<string, unknown> | null,
  callback: null as GsiCallback | null,
  fetchNonce: vi.fn(),
  login: vi.fn(),
  link: vi.fn(),
  emailLogin: vi.fn(),
  passwordLogin: vi.fn(),
  refresh: vi.fn(),
  routerReplace: vi.fn(),
  getTenant: vi.fn(),
  getMyProfile: vi.fn(),
  getMyBusinessApplication: vi.fn(),
  authState: {
    user: null,
    isAuthenticated: false,
  } as { user: unknown; isAuthenticated: boolean },
}));

vi.mock("@/lib/api", async (importActual) => {
  const actual = await importActual<typeof import("@/lib/api")>();
  return {
    ...actual,
    getTenant: h.getTenant,
    getMyProfile: h.getMyProfile,
    getMyBusinessApplication: h.getMyBusinessApplication,
  };
});

vi.mock("@/services/authService", () => ({
  authService: {
    fetchGoogleNonce: (...a: unknown[]) => h.fetchNonce(...a),
    loginWithGoogleCredential: (...a: unknown[]) => h.login(...a),
    linkGoogleCredential: (...a: unknown[]) => h.link(...a),
    loginWithEmail: (...a: unknown[]) => h.emailLogin(...a),
    loginWithPassword: (...a: unknown[]) => h.passwordLogin(...a),
    getUser: vi.fn(),
    logout: vi.fn(),
  },
}));

vi.mock("@/contexts/AuthContext", () => ({
  useAuth: () => ({
    user: h.authState.user,
    isAuthenticated: h.authState.isAuthenticated,
    loading: false,
    logout: vi.fn(),
    refresh: (...a: unknown[]) => h.refresh(...a),
  }),
}));

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: h.routerReplace }),
  useSearchParams: () => new URLSearchParams(),
}));

vi.mock("goey-toast", () => ({
  gooeyToast: { success: vi.fn(), error: vi.fn() },
}));

function installGoogle() {
  h.initialize.mockImplementation(
    (options: { callback: GsiCallback }) => {
      h.initOptions = options as unknown as Record<string, unknown>;
      h.callback = options.callback;
    },
  );
  Object.defineProperty(window, "google", {
    value: {
      accounts: {
        id: {
          initialize: h.initialize,
          renderButton: h.renderButton,
          disableAutoSelect: h.disableAutoSelect,
        },
      },
    },
    configurable: true,
  });
}

beforeEach(() => {
  vi.clearAllMocks();
  h.initOptions = null;
  h.callback = null;
  h.authState = { user: null, isAuthenticated: false };
  h.fetchNonce.mockResolvedValue({ nonce: "nonce-1" });
  h.refresh.mockResolvedValue(null);
  h.getTenant.mockResolvedValue({
    tenant: {
      id: "t1",
      user_id: "u1",
      name: "Repostería La Flor",
      currency: "ARS",
      city: null,
    },
  });
  h.getMyBusinessApplication.mockResolvedValue(null);
  installGoogle();
});

describe("LoginForm", () => {
  it("without a client id: no GSI button, honest 'not configured' text", () => {
    renderWithProviders(<LoginForm />);

    expect(
      screen.getByText("Acceso con Google no configurado"),
    ).toBeInTheDocument();
    expect(h.initialize).not.toHaveBeenCalled();
    expect(h.renderButton).not.toHaveBeenCalled();
    expect(h.fetchNonce).not.toHaveBeenCalled();
  });

  it("fetches the nonce and initializes with nonce + client_id, then renders the button", async () => {
    renderWithProviders(<LoginForm googleClientId="client-123" />);

    await waitFor(() => expect(h.renderButton).toHaveBeenCalledTimes(1));
    expect(h.fetchNonce).toHaveBeenCalledTimes(1);
    expect(h.initOptions).toMatchObject({
      client_id: "client-123",
      nonce: "nonce-1",
      auto_select: false,
      cancel_on_tap_outside: true,
    });
    const [el, opts] = h.renderButton.mock.calls[0] as [
      HTMLElement,
      Record<string, unknown>,
    ];
    expect(el).toBeInstanceOf(HTMLElement);
    expect(opts).toMatchObject({
      theme: "outline",
      size: "large",
      text: "continue_with",
    });
  });

  it("on credential: POSTs it, refreshes auth and redirects by role", async () => {
    h.login.mockResolvedValue({
      user_id: "u1",
      email: "u@gmail.com",
      role: "admin",
      state: "signed_in",
    });
    renderWithProviders(<LoginForm googleClientId="client-123" />);
    await waitFor(() => expect(h.callback).not.toBeNull());

    await act(async () => {
      h.callback!({ credential: "jwt-1" });
    });

    expect(h.login).toHaveBeenCalledWith("jwt-1");
    await waitFor(() => expect(h.refresh).toHaveBeenCalled());
    await waitFor(() => expect(h.routerReplace).toHaveBeenCalledWith("/admin"));
  });

  it("on credential with no tenant (404, role negocio): redirects to /onboarding/tenant", async () => {
    h.login.mockResolvedValue({
      user_id: "u1",
      email: "u@gmail.com",
      role: "negocio",
      state: "signed_in",
    });
    h.getTenant.mockRejectedValue(new ApiError(404, "Tenant not found"));
    renderWithProviders(<LoginForm googleClientId="client-123" />);
    await waitFor(() => expect(h.callback).not.toBeNull());

    await act(async () => {
      h.callback!({ credential: "jwt-1" });
    });

    await waitFor(() =>
      expect(h.routerReplace).toHaveBeenCalledWith("/onboarding/tenant"),
    );
    expect(h.routerReplace).not.toHaveBeenCalledWith("/products");
    expect(h.getMyProfile).not.toHaveBeenCalled();
  });

  it("on credential with role negocio and a tenant network error: does not block, goes to the role target", async () => {
    h.login.mockResolvedValue({
      user_id: "u1",
      email: "u@gmail.com",
      role: "negocio",
      state: "signed_in",
    });
    h.getTenant.mockRejectedValue(new TypeError("Failed to fetch"));
    renderWithProviders(<LoginForm googleClientId="client-123" />);
    await waitFor(() => expect(h.callback).not.toBeNull());

    await act(async () => {
      h.callback!({ credential: "jwt-1" });
    });

    await waitFor(() =>
      expect(h.routerReplace).toHaveBeenCalledWith("/products"),
    );
    expect(h.routerReplace).not.toHaveBeenCalledWith("/onboarding/tenant");
  });

  it("on credential with role customer and incomplete profile: redirects to /onboarding/choice without touching tenant", async () => {
    h.login.mockResolvedValue({
      user_id: "u1",
      email: "u@gmail.com",
      role: "customer",
      state: "signed_in",
    });
    h.getMyProfile.mockResolvedValue({
      first_name: "María",
      last_name: null,
      birthdate: null,
      phone: "3574123456",
      onboarding_complete: false,
    });
    renderWithProviders(<LoginForm googleClientId="client-123" />);
    await waitFor(() => expect(h.callback).not.toBeNull());

    await act(async () => {
      h.callback!({ credential: "jwt-1" });
    });

    await waitFor(() =>
      expect(h.routerReplace).toHaveBeenCalledWith("/onboarding/choice"),
    );
    expect(h.getTenant).not.toHaveBeenCalled();
  });

  it("on credential with role customer and a pending business application: redirects to the business status screen", async () => {
    h.login.mockResolvedValue({
      user_id: "u1",
      email: "u@gmail.com",
      role: "customer",
      state: "signed_in",
    });
    h.getMyBusinessApplication.mockResolvedValue({ status: "pending" });
    h.getMyProfile.mockResolvedValue({
      first_name: "María",
      last_name: null,
      birthdate: null,
      phone: "3574123456",
      onboarding_complete: false,
    });
    renderWithProviders(<LoginForm googleClientId="client-123" />);
    await waitFor(() => expect(h.callback).not.toBeNull());

    await act(async () => {
      h.callback!({ credential: "jwt-1" });
    });

    await waitFor(() =>
      expect(h.routerReplace).toHaveBeenCalledWith(
        "/onboarding/business/status",
      ),
    );
    expect(h.getTenant).not.toHaveBeenCalled();
    expect(h.getMyProfile).not.toHaveBeenCalled();
  });

  it("on credential with role customer and complete profile: goes to the role target", async () => {
    h.login.mockResolvedValue({
      user_id: "u1",
      email: "u@gmail.com",
      role: "customer",
      state: "signed_in",
    });
    h.getMyProfile.mockResolvedValue({
      first_name: "María",
      last_name: "González",
      birthdate: "1990-05-14",
      phone: "3574123456",
      onboarding_complete: true,
    });
    renderWithProviders(<LoginForm googleClientId="client-123" />);
    await waitFor(() => expect(h.callback).not.toBeNull());

    await act(async () => {
      h.callback!({ credential: "jwt-1" });
    });

    await waitFor(() =>
      expect(h.routerReplace).toHaveBeenCalledWith("/products"),
    );
    expect(h.getTenant).not.toHaveBeenCalled();
  });

  it("409 no_account: shows the backend message in an alert", async () => {
    h.login.mockRejectedValue(
      new ApiError(409, "conflict", {
        detail: {
          message: "Revisá tu email de compra para crear tu cuenta.",
          state: "no_account",
        },
      }),
    );
    renderWithProviders(<LoginForm googleClientId="client-123" />);
    await waitFor(() => expect(h.callback).not.toBeNull());

    await act(async () => {
      h.callback!({ credential: "jwt-1" });
    });

    expect(
      screen.getByText("Revisá tu email de compra para crear tu cuenta."),
    ).toBeInTheDocument();
    expect(h.refresh).not.toHaveBeenCalled();
    expect(h.routerReplace).not.toHaveBeenCalled();
  });

  it("409 link_pending: shows the backend message in an alert", async () => {
    h.login.mockRejectedValue(
      new ApiError(409, "conflict", {
        detail: {
          message: "Confirmá tu cuenta para enlazar Google.",
          state: "link_pending",
        },
      }),
    );
    renderWithProviders(<LoginForm googleClientId="client-123" />);
    await waitFor(() => expect(h.callback).not.toBeNull());

    await act(async () => {
      h.callback!({ credential: "jwt-1" });
    });

    expect(
      screen.getByText("Confirmá tu cuenta para enlazar Google."),
    ).toBeInTheDocument();
  });

  it("401: shows the fixed 'could not validate' message", async () => {
    h.login.mockRejectedValue(new ApiError(401, "Invalid Google token"));
    renderWithProviders(<LoginForm googleClientId="client-123" />);
    await waitFor(() => expect(h.callback).not.toBeNull());

    await act(async () => {
      h.callback!({ credential: "bad-jwt" });
    });

    expect(
      screen.getByText(
        "No pudimos validar tu cuenta de Google. Volvé a intentar.",
      ),
    ).toBeInTheDocument();
  });

  it("other errors: toast, no alert, no redirect", async () => {
    h.login.mockRejectedValue(new Error("network down"));
    renderWithProviders(<LoginForm googleClientId="client-123" />);
    await waitFor(() => expect(h.callback).not.toBeNull());

    await act(async () => {
      h.callback!({ credential: "jwt-1" });
    });

    expect(vi.mocked(gooeyToast.error)).toHaveBeenCalled();
    expect(h.refresh).not.toHaveBeenCalled();
    expect(h.routerReplace).not.toHaveBeenCalled();
  });

  it("when authenticated: credential goes to /link, not /signin", async () => {
    h.authState = {
      user: { id: "u1", email: "u@gmail.com", role: "customer" },
      isAuthenticated: true,
    };
    h.link.mockResolvedValue({
      user_id: "u1",
      email: "u@gmail.com",
      role: "customer",
      google_id: "sub-1",
      state: "linked",
    });
    h.getMyProfile.mockResolvedValue({
      first_name: "María",
      last_name: "González",
      birthdate: "1990-05-14",
      phone: "3574123456",
      onboarding_complete: true,
    });
    renderWithProviders(<LoginForm googleClientId="client-123" />);
    await waitFor(() => expect(h.callback).not.toBeNull());

    await act(async () => {
      h.callback!({ credential: "jwt-1" });
    });

    expect(h.link).toHaveBeenCalledWith("jwt-1");
    expect(h.login).not.toHaveBeenCalled();
    await waitFor(() => expect(h.refresh).toHaveBeenCalled());
    await waitFor(() => expect(h.routerReplace).toHaveBeenCalledWith("/products"));
  });

  it("when authenticated: link 409 already_linked shows the backend message", async () => {
    h.authState = {
      user: { id: "u1", email: "u@gmail.com", role: "customer" },
      isAuthenticated: true,
    };
    h.link.mockRejectedValue(
      new ApiError(409, "conflict", {
        detail: {
          message: "Tu cuenta de Google ya está enlazada a otra cuenta.",
          state: "already_linked",
        },
      }),
    );
    renderWithProviders(<LoginForm googleClientId="client-123" />);
    await waitFor(() => expect(h.callback).not.toBeNull());

    await act(async () => {
      h.callback!({ credential: "jwt-1" });
    });

    expect(
      screen.getByText("Tu cuenta de Google ya está enlazada a otra cuenta."),
    ).toBeInTheDocument();
    expect(h.refresh).not.toHaveBeenCalled();
    expect(h.routerReplace).not.toHaveBeenCalled();
  });

  it("when authenticated: link 403 email mismatch shows the backend message", async () => {
    h.authState = {
      user: { id: "u1", email: "u@gmail.com", role: "customer" },
      isAuthenticated: true,
    };
    const msg =
      "El email de tu cuenta de Google no coincide con el de esta cuenta.";
    h.link.mockRejectedValue(new ApiError(403, msg, { detail: msg }));
    renderWithProviders(<LoginForm googleClientId="client-123" />);
    await waitFor(() => expect(h.callback).not.toBeNull());

    await act(async () => {
      h.callback!({ credential: "jwt-1" });
    });

    expect(screen.getByText(msg)).toBeInTheDocument();
    expect(h.refresh).not.toHaveBeenCalled();
    expect(h.routerReplace).not.toHaveBeenCalled();
  });

  it("link_pending with devEmailLogin: message + dev email form", async () => {
    h.login.mockRejectedValue(
      new ApiError(409, "conflict", {
        detail: {
          message: "Confirmá tu cuenta para enlazar Google.",
          state: "link_pending",
        },
      }),
    );
    renderWithProviders(
      <LoginForm googleClientId="client-123" devEmailLogin />,
    );
    await waitFor(() => expect(h.callback).not.toBeNull());

    await act(async () => {
      h.callback!({ credential: "jwt-1" });
    });

    expect(
      screen.getByText("Confirmá tu cuenta para enlazar Google."),
    ).toBeInTheDocument();
    expect(
      screen.getByLabelText("Email (solo desarrollo)"),
    ).toBeInTheDocument();
  });

  it("dev email form: POSTs /auth/login, refreshes, asks to re-auth with Google", async () => {
    h.emailLogin.mockResolvedValue({
      user_id: "u1",
      email: "u@example.com",
      role: "customer",
    });
    renderWithProviders(
      <LoginForm googleClientId="client-123" devEmailLogin />,
    );

    await act(async () => {
      fireEvent.change(screen.getByLabelText("Email (solo desarrollo)"), {
        target: { value: "u@example.com" },
      });
    });
    await act(async () => {
      fireEvent.click(screen.getByTestId("dev-email-submit"));
    });

    expect(h.emailLogin).toHaveBeenCalledWith("u@example.com");
    await waitFor(() => expect(h.refresh).toHaveBeenCalled());
    expect(
      screen.getByText(
        "Ahora volvé a ingresar con Google para enlazar tu cuenta.",
      ),
    ).toBeInTheDocument();
  });

  it("link_pending without devEmailLogin: message only, no form", async () => {
    h.login.mockRejectedValue(
      new ApiError(409, "conflict", {
        detail: {
          message: "Confirmá tu cuenta para enlazar Google.",
          state: "link_pending",
        },
      }),
    );
    renderWithProviders(<LoginForm googleClientId="client-123" />);
    await waitFor(() => expect(h.callback).not.toBeNull());

    await act(async () => {
      h.callback!({ credential: "jwt-1" });
    });

    expect(
      screen.getByText("Confirmá tu cuenta para enlazar Google."),
    ).toBeInTheDocument();
    expect(
      screen.queryByLabelText("Email (solo desarrollo)"),
    ).toBeNull();
  });
});

describe("LoginForm email + password (RF-P1-22)", () => {
  const PASSWORD = "MiGata2026";

  beforeEach(() => {
    window.sessionStorage.clear();
  });

  afterEach(() => {
    vi.useRealTimers();
    window.sessionStorage.clear();
  });

  function fillPasswordForm() {
    fireEvent.change(screen.getByTestId("login-email"), {
      target: { value: "u@example.com" },
    });
    fireEvent.change(screen.getByTestId("login-password"), {
      target: { value: PASSWORD },
    });
  }

  it("renders the email + password form even without a Google client id", () => {
    renderWithProviders(<LoginForm />);

    expect(screen.getByTestId("login-email")).toBeInTheDocument();
    expect(screen.getByTestId("login-password")).toBeInTheDocument();
    expect(screen.getByTestId("login-submit")).toBeInTheDocument();
  });

  it("submit: POSTs email + password, refreshes and redirects by role", async () => {
    h.passwordLogin.mockResolvedValue({
      user_id: "u1",
      email: "u@example.com",
      role: "customer",
    });
    h.getMyProfile.mockResolvedValue({
      first_name: "María",
      last_name: "González",
      birthdate: "1990-05-14",
      phone: "3574123456",
      onboarding_complete: true,
    });
    renderWithProviders(<LoginForm googleClientId="client-123" />);
    fillPasswordForm();

    await act(async () => {
      fireEvent.click(screen.getByTestId("login-submit"));
    });

    expect(h.passwordLogin).toHaveBeenCalledWith("u@example.com", PASSWORD);
    await waitFor(() => expect(h.refresh).toHaveBeenCalled());
    await waitFor(() =>
      expect(h.routerReplace).toHaveBeenCalledWith("/products"),
    );
  });

  it("401: shows the identical generic hint, no redirect", async () => {
    h.passwordLogin.mockRejectedValue(
      new ApiError(401, "Email o contraseña incorrectos"),
    );
    renderWithProviders(<LoginForm googleClientId="client-123" />);
    fillPasswordForm();

    await act(async () => {
      fireEvent.click(screen.getByTestId("login-submit"));
    });

    await waitFor(() =>
      expect(screen.getByTestId("login-error")).toHaveTextContent(
        "Email o contraseña incorrectos.",
      ),
    );
    expect(h.refresh).not.toHaveBeenCalled();
    expect(h.routerReplace).not.toHaveBeenCalled();
  });

  it("429: shows the mm:ss countdown, disables the CTA and persists to sessionStorage", async () => {
    h.passwordLogin.mockRejectedValue(
      new ApiError(429, "bloqueada", null, 3600),
    );
    renderWithProviders(<LoginForm googleClientId="client-123" />);
    fillPasswordForm();

    await act(async () => {
      fireEvent.click(screen.getByTestId("login-submit"));
    });

    await waitFor(() =>
      expect(screen.getByTestId("login-lockout")).toHaveTextContent(
        "Volvé a intentar en 60:00",
      ),
    );
    expect(screen.getByTestId("login-submit")).toBeDisabled();
    const stored = Number(
      window.sessionStorage.getItem("login-lockout:u@example.com"),
    );
    expect(stored).toBeGreaterThan(Date.now() + 3590 * 1000);
    expect(stored).toBeLessThanOrEqual(Date.now() + 3600 * 1000);
  });

  it("lockout survives a remount for the same email (sessionStorage)", () => {
    window.sessionStorage.setItem(
      "login-lockout:u@example.com",
      String(Date.now() + 300 * 1000),
    );
    renderWithProviders(<LoginForm googleClientId="client-123" />);
    fillPasswordForm();

    expect(
      screen.getByTestId("login-lockout"),
    ).toHaveTextContent("Volvé a intentar en 5:00");
    expect(screen.getByTestId("login-submit")).toBeDisabled();
  });

  it("lockout countdown expires and re-enables the CTA", () => {
    vi.useFakeTimers();
    window.sessionStorage.setItem(
      "login-lockout:u@example.com",
      String(Date.now() + 2 * 1000),
    );
    renderWithProviders(<LoginForm googleClientId="client-123" />);
    fillPasswordForm();

    expect(screen.getByTestId("login-lockout")).toBeInTheDocument();
    expect(screen.getByTestId("login-submit")).toBeDisabled();

    act(() => {
      vi.advanceTimersByTime(1000);
    });
    act(() => {
      vi.advanceTimersByTime(1000);
    });
    act(() => {
      vi.advanceTimersByTime(1000);
    });

    expect(screen.queryByTestId("login-lockout")).toBeNull();
    expect(screen.getByTestId("login-submit")).toBeEnabled();
    expect(
      window.sessionStorage.getItem("login-lockout:u@example.com"),
    ).toBeNull();
  });

  it("double submit: a second click while pending does not fire a second request", async () => {
    let resolveLogin: (v: unknown) => void = () => undefined;
    h.passwordLogin.mockReturnValue(
      new Promise((resolve) => {
        resolveLogin = resolve;
      }),
    );
    renderWithProviders(<LoginForm googleClientId="client-123" />);
    fillPasswordForm();
    const submit = screen.getByTestId("login-submit");

    await act(async () => {
      fireEvent.click(submit);
      fireEvent.click(submit);
    });

    expect(h.passwordLogin).toHaveBeenCalledTimes(1);
    resolveLogin({
      user_id: "u1",
      email: "u@example.com",
      role: "customer",
    });
    await waitFor(() => expect(h.refresh).toHaveBeenCalled());
  });
});
