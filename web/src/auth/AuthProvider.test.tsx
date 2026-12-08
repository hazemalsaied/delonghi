// Exigences visées : API-02 — toute route non publique exige un jeton Firebase
// Authentication valide, que le client API doit donc envoyer en
// `Authorization: Bearer …` ; UI-01 pour le socle React.
// Aucun appel réseau (QA-06) : `firebase/auth` et `firebase/app` sont simulés avec
// `vi.mock`, la connexion Google n'ouvre jamais de fenêtre et ne contacte jamais
// Google.
// Non traçable par `scripts/trace.py` : voir `tests/unit/web/test_front_socle.py`.

import { act, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

// --- Faux SDK Firebase ---------------------------------------------------------------

type FakeUser = {
  uid: string;
  email: string | null;
  displayName: string | null;
  getIdToken: () => Promise<string>;
};

const GOOGLE_USER: FakeUser = {
  uid: "uid-123",
  email: "tester@example.test",
  displayName: "Testeuse",
  getIdToken: () => Promise.resolve("fake-id-token"),
};

/** Abonnés à `onAuthStateChanged`, pour simuler la connexion et la déconnexion. */
const listeners: ((user: FakeUser | null) => void)[] = [];
let currentUser: FakeUser | null = null;

function emit(user: FakeUser | null) {
  currentUser = user;
  for (const listener of listeners) listener(user);
}

vi.mock("firebase/app", () => ({
  initializeApp: vi.fn(() => ({ name: "fake-app" })),
  getApps: vi.fn(() => []),
  getApp: vi.fn(() => ({ name: "fake-app" })),
}));

vi.mock("firebase/auth", () => ({
  getAuth: vi.fn(() => ({
    get currentUser() {
      return currentUser;
    },
  })),
  GoogleAuthProvider: class {},
  signInWithPopup: vi.fn(async () => {
    emit(GOOGLE_USER);
    return { user: GOOGLE_USER };
  }),
  signOut: vi.fn(async () => {
    emit(null);
  }),
  onAuthStateChanged: vi.fn((_auth: unknown, cb: (user: FakeUser | null) => void) => {
    listeners.push(cb);
    cb(currentUser);
    return () => {
      const index = listeners.indexOf(cb);
      if (index >= 0) listeners.splice(index, 1);
    };
  }),
}));

import { AuthProvider, useAuth } from "@/auth/AuthProvider";

// --- Harnais -------------------------------------------------------------------------

let signIn: () => Promise<void>;
let signOutCurrent: () => Promise<void>;

function Probe() {
  const auth = useAuth();
  signIn = auth.signInWithGoogle;
  signOutCurrent = auth.signOutUser;
  return <span data-testid="identity">{auth.user ? auth.user.email : "anonymous"}</span>;
}

function renderAuth() {
  return render(
    <AuthProvider>
      <Probe />
    </AuthProvider>,
  );
}

beforeEach(() => {
  listeners.length = 0;
  currentUser = null;
  vi.clearAllMocks();
});

describe("AuthProvider", () => {
  it("n'expose aucune identité avant la connexion", async () => {
    renderAuth();
    await waitFor(() => expect(screen.getByTestId("identity").textContent).toBe("anonymous"));
  });

  it("expose l'identité après une connexion Google simulée", async () => {
    renderAuth();
    await act(async () => {
      await signIn();
    });
    await waitFor(() =>
      expect(screen.getByTestId("identity").textContent).toBe(GOOGLE_USER.email),
    );
  });

  it("n'expose plus l'identité après la déconnexion", async () => {
    renderAuth();
    await act(async () => {
      await signIn();
    });
    await act(async () => {
      await signOutCurrent();
    });
    await waitFor(() => expect(screen.getByTestId("identity").textContent).toBe("anonymous"));
  });
});

// --- Client API : jeton en Bearer (API-02) -------------------------------------------

/** Remplace `fetch` par un faux qui répond 200 sans jamais sortir (QA-06). Les
 * paramètres sont typés pour pouvoir relire l'appel reçu. */
function stubFetch() {
  const fetchMock = vi.fn(
    async (_input: Request | string | URL, _init?: RequestInit) =>
      new Response(JSON.stringify({}), {
        status: 200,
        headers: { "content-type": "application/json" },
      }),
  );
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

/** Les en-têtes du premier appel reçu, que `fetch` ait été appelé avec un `Request`
 * (ce que fait `openapi-fetch`) ou avec une URL et des options. */
function sentHeaders(fetchMock: ReturnType<typeof stubFetch>): Headers {
  const call = fetchMock.mock.calls[0];
  expect(call).toBeDefined();
  const [input, init] = call as [Request | string | URL, RequestInit | undefined];
  return input instanceof Request ? input.headers : new Headers(init?.headers);
}

describe("client API", () => {
  it("envoie le jeton d'identité Firebase en Authorization: Bearer", async () => {
    emit(GOOGLE_USER);
    const fetchMock = stubFetch();

    const { apiClient } = await import("@/api/client");
    await apiClient.GET("/me", {});

    expect(fetchMock).toHaveBeenCalled();
    const headers = sentHeaders(fetchMock);
    expect(headers.get("Authorization")).toBe("Bearer fake-id-token");

    vi.unstubAllGlobals();
  });

  it("n'envoie pas d'en-tête Authorization quand personne n'est connecté", async () => {
    emit(null);
    const fetchMock = stubFetch();

    const { apiClient } = await import("@/api/client");
    await apiClient.GET("/public/books", {});

    const headers = sentHeaders(fetchMock);
    expect(headers.get("Authorization")).toBeNull();

    vi.unstubAllGlobals();
  });
});
