// ========== ADMIN MODE CLOSE DECISIONS ==========

export const shouldPromptForAdminMode = (background: boolean, retried: boolean): boolean =>
  !background && !retried;

export const didAdminModeTimeOut = (wasOpen: boolean, isOpen: boolean, locking: boolean): boolean =>
  wasOpen && !isOpen && !locking;
