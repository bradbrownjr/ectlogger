/// <reference types="vite/client" />

interface ImportMetaEnv {
  readonly VITE_API_URL: string
  // Documentation site origin for a test instance; unset in production (utils/docsLinks.ts).
  readonly VITE_DOCS_ORIGIN?: string
}

interface ImportMeta {
  readonly env: ImportMetaEnv
}

// Injected by vite.config.ts's `define` from the git commit short SHA at
// build time. See useBuildVersion.ts.
declare const __BUILD_ID__: string
