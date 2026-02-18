import { createContext, useContext, useState, useCallback, type ReactNode } from 'react';

interface ConfigPanelState {
  isOpen: boolean;
  open: () => void;
  close: () => void;
  toggle: () => void;
}

const ConfigPanelContext = createContext<ConfigPanelState | null>(null);

export function ConfigPanelProvider({ children }: { children: ReactNode }) {
  const [isOpen, setIsOpen] = useState(false);
  const open = useCallback(() => setIsOpen(true), []);
  const close = useCallback(() => setIsOpen(false), []);
  const toggle = useCallback(() => setIsOpen(prev => !prev), []);

  return (
    <ConfigPanelContext.Provider value={{ isOpen, open, close, toggle }}>
      {children}
    </ConfigPanelContext.Provider>
  );
}

export function useConfigPanel() {
  const ctx = useContext(ConfigPanelContext);
  if (!ctx) throw new Error('useConfigPanel must be used within ConfigPanelProvider');
  return ctx;
}
