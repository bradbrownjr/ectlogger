import tseslint from 'typescript-eslint'
import reactHooks from 'eslint-plugin-react-hooks'

export default tseslint.config(
  { ignores: ['dist/**', 'node_modules/**'] },
  {
    files: ['src/**/*.{ts,tsx}'],
    // Use only the TypeScript-specific recommended rules; skip js/recommended
    // to avoid flagging pre-existing style issues in the codebase.
    extends: [...tseslint.configs.recommended],
    plugins: {
      'react-hooks': reactHooks,
    },
    rules: {
      // Core goal: catch unused imports and variables (future orphans).
      'no-unused-vars': 'off',
      '@typescript-eslint/no-unused-vars': ['error', {
        argsIgnorePattern: '^_',
        varsIgnorePattern: '^_',
        caughtErrorsIgnorePattern: '^_',
      }],
      // MUI 9's Typography takes "warning" and "textSecondary", and ignores "warning.main"
      // and "text.secondary" without an error, so the text loses its color.
      'no-restricted-syntax': ['error', {
        selector: 'JSXOpeningElement[name.name="Typography"] > JSXAttribute[name.name="color"] Literal[value=/\\w\\.\\w/]',
        message: 'Typography ignores a dotted color. Use color="textSecondary" or "warning", or sx={{ color: "text.secondary" }}.',
      }],
      // Large libraries that load with the first PDF, not with the app.
      'no-restricted-imports': 'off',
      '@typescript-eslint/no-restricted-imports': ['error', {
        paths: ['jspdf', 'html2canvas'].map((name) => ({
          name, allowTypeImports: true, message: 'Use loadPdfTools() from utils/loadPdfTools, or everyone downloads it with the first page.',
        })),
      }],
      // Suppress rules that would block CI on pre-existing code patterns.
      '@typescript-eslint/no-explicit-any': 'off',
      '@typescript-eslint/ban-ts-comment': 'off',
      '@typescript-eslint/no-empty-object-type': 'off',
      // React hooks rules — the codebase already has eslint-disable comments
      // for these, so the plugin must be loaded or those comments error.
      'react-hooks/rules-of-hooks': 'error',
      'react-hooks/exhaustive-deps': 'warn',
    },
  },
  {
    // Loaded on demand themselves, or tests
    files: ['src/utils/pdfLibraries.ts', 'src/utils/teamPocketNotebook.ts', 'src/**/*.test.ts'],
    rules: { '@typescript-eslint/no-restricted-imports': 'off' },
  },
)
