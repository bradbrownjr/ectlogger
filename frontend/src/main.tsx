import React from 'react'
import ReactDOM from 'react-dom/client'
import App from './App.tsx'
import { reloadOnMissingFile } from './utils/reloadOnMissingFile'

reloadOnMissingFile()

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
)
