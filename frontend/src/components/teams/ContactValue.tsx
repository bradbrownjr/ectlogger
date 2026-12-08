import type { ReactNode } from 'react';

// Keep displayed contact values and the inputs that contain them in one place
// for the public-mode Sensitive wrapper.
export default function ContactValue({ children }: { children: ReactNode }) {
  return <>{children}</>;
}
