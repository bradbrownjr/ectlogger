import { defineConfig, loadEnv, type Plugin } from 'vite'
import react from '@vitejs/plugin-react'
import { execSync } from 'child_process'
import { writeFileSync } from 'fs'
import { fileURLToPath } from 'url'
import { dirname, resolve } from 'path'

const __dirname = dirname(fileURLToPath(import.meta.url))

// Short commit SHA identifies this build. Deliberately not a timestamp: a
// backend-only deploy that rebuilds the frontend from an unchanged commit
// must produce the SAME id, or every deploy would falsely tell open tabs
// a new frontend shipped even when nothing about the frontend changed.
function getBuildId(): string {
  try {
    return execSync('git rev-parse --short HEAD', { cwd: __dirname }).toString().trim()
  } catch {
    return 'unknown'
  }
}

// Writes <outDir>/version.json after the build so a running tab can poll it
// to learn the server's current build id. This must be a plain static file,
// never embedded in the hashed JS bundle -- the whole point is for an old,
// already-loaded tab (running old JS) to detect a NEW id without reloading.
// Reads the resolved outDir via configResolved rather than hardcoding
// "dist" -- a build with a custom --outDir (e.g. building a prod-targeted
// bundle on beta into dist-prod/ so version.json ships in the same tarball
// as everything else) used to silently write into dist/ instead, leaving
// the actual output directory without one.
function writeVersionFile(buildId: string): Plugin {
  let outDir = 'dist'
  return {
    name: 'write-version-file',
    configResolved(config) {
      outDir = config.build.outDir
    },
    closeBundle() {
      writeFileSync(resolve(__dirname, outDir, 'version.json'), JSON.stringify({ buildId }))
    },
  }
}

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '')
  const buildId = getBuildId()

  // Parse allowed hosts from environment variable
  // Format: comma-separated list, e.g., "ect.example.com,localhost"
  // Default: localhost only (secure by default)
  const allowedHosts = env.VITE_ALLOWED_HOSTS 
    ? env.VITE_ALLOWED_HOSTS.split(',').map(h => h.trim())
    : ['localhost', '127.0.0.1']
  
  // Backend port - can be configured via VITE_BACKEND_PORT or defaults to 8000
  const backendPort = env.VITE_BACKEND_PORT || '8000'

  // Frontend port - FRONTEND_PORT in frontend/.env, defaults to 3000. Lets a
  // second instance on the same host (the feature/teams test instance) take
  // its own port. start.sh reads the same key for `vite preview`.
  const frontendPort = Number(env.FRONTEND_PORT) || 3000
  
  return {
    plugins: [react(), writeVersionFile(buildId)],
    define: {
      __BUILD_ID__: JSON.stringify(buildId),
    },
    resolve: {
      alias: [
        // Icon imports go to MUI's ES module copy. `@mui/icons-material/Radio`
        // is a CommonJS file in MUI v5 (the ES copy is esm/Radio.js), and
        // since Vite 8 a default import of CommonJS from a "type": "module"
        // package is the whole module.exports object, not its .default
        // (Vite 8 migration guide, "Consistent CommonJS Interop"). Every one
        // of the ~585 icon imports then rendered an object and React threw
        // error #130 on the first page. Later MUI releases (6.x, 7) ship an
        // exports map that does this themselves; drop this alias then.
        { find: /^@mui\/icons-material\/([^/]+)$/, replacement: '@mui/icons-material/esm/$1' },
      ],
    },
    build: {
      // Production is a 1.8 GB VPS with no swap, and gzip-sizing a ~3 MB bundle
      // is the peak-memory moment of the whole build. It is pure console
      // reporting -- nothing consumes the number -- but being killed there is
      // NOT harmless: the writeVersionFile plugin's closeBundle hook runs after
      // it, so a kill at that point leaves dist/ complete except for
      // version.json, and every open tab silently loses update detection while
      // the site itself looks perfectly healthy. That happened on 2026-09-03,
      // even with NODE_OPTIONS=--max-old-space-size=1024. Keep the heap cap and
      // the post-build checks anyway; this just removes the biggest spike.
      reportCompressedSize: false,
    },
    server: {
      port: frontendPort,
      // Restrict hosts to configured list for security
      // Set VITE_ALLOWED_HOSTS in frontend/.env for custom domains
      allowedHosts,
      proxy: {
        '/api': {
          target: `http://localhost:${backendPort}`,
          changeOrigin: true,
        },
        '/ws': {
          target: `ws://localhost:${backendPort}`,
          ws: true,
        }
      }
    },
    // `vite preview` serves the built dist/ (fast, production-like) while still
    // proxying /api and /ws to the backend exactly like the dev server. Used on
    // beta when serving a production build instead of the HMR dev server so
    // headless tooling loads the app in ~1-2s instead of a slow dev cold-start.
    preview: {
      port: frontendPort,
      allowedHosts,
      proxy: {
        '/api': {
          target: `http://localhost:${backendPort}`,
          changeOrigin: true,
        },
        '/ws': {
          target: `ws://localhost:${backendPort}`,
          ws: true,
        }
      }
    }
  }
})
