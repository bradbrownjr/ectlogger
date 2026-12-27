import { showFlashNotice } from './flashNotice';

// ========== PDF LIBRARIES, WHEN A PDF IS MADE ==========
// jsPDF and html2canvas are a large part of the app and most visitors never
// save a PDF or an image, so they download with the first one. Never import
// either directly from a page or a component: that puts them back in
// everyone's first download (eslint.config.js refuses it).
export const loadPdfTools = async () => {
  try {
    return await import('./pdfLibraries');
  } catch (error) {
    // The buttons that save a PDF or an image mostly log a failure, so say it here
    showFlashNotice("The file couldn't be made. Check your connection and try again.");
    throw error;
  }
};

/** Fetch them ahead of time, so net control can still save a PDF if the connection drops. */
export const fetchPdfToolsEarly = () => { import('./pdfLibraries').catch(() => undefined); };
