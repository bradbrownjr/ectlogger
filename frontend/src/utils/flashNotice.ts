// ========== FLASH NOTICE ==========
// A short message that has to survive a page change, such as "This demo net was
// deleted." shown after the net page sends you elsewhere. <FlashNotice /> sits
// above the routes in App.tsx and listens for it.

export const FLASH_NOTICE_EVENT = 'flashNotice';

export const showFlashNotice = (message: string): void => {
  if (typeof window !== 'undefined' && window.dispatchEvent) {
    window.dispatchEvent(new CustomEvent(FLASH_NOTICE_EVENT, { detail: message }));
  }
};
