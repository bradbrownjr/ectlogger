import { createContext, useContext, useEffect, type ReactNode } from 'react';
import useLocalStorage from '../hooks/useLocalStorage';
import { STORAGE_KEYS } from '../utils/localStorageKeys';

export const PublicModeContext = createContext({ enabled: false, setEnabled: (_enabled: boolean) => {} });

export function PublicModeProvider({ children }: { children: ReactNode }) {
  const [enabled, setEnabled] = useLocalStorage(STORAGE_KEYS.PUBLIC_MODE, false);

  useEffect(() => {
    const sync = (event: StorageEvent) => {
      if (event.storageArea === window.localStorage && (event.key === STORAGE_KEYS.PUBLIC_MODE || event.key === null)) {
        // Read the latest setting in case several tabs updated it in quick succession.
        const latest = window.localStorage.getItem(STORAGE_KEYS.PUBLIC_MODE) === 'true';
        if (latest !== enabled) setEnabled(latest);
      }
    };
    window.addEventListener('storage', sync);
    return () => window.removeEventListener('storage', sync);
  }, [enabled, setEnabled]);

  return <PublicModeContext.Provider value={{ enabled: enabled === true, setEnabled }}>{children}</PublicModeContext.Provider>;
}

export const usePublicMode = () => useContext(PublicModeContext);
