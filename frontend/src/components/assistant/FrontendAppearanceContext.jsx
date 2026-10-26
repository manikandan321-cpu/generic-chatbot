// VendorLogoAppearanceContextV1
import { createContext, useContext } from "react";

export const FrontendAppearanceContext = createContext(null);

/** Render the vendor's applied logo in existing assistant-brand icon containers. */
export function FrontendBrandLogo({ children }) {
  const settings = useContext(FrontendAppearanceContext);
  if (settings?.enabled === true && typeof settings.logoUrl === "string" && settings.logoUrl) {
    return (
      <img
        className="frontend-brand-logo-image"
        src={settings.logoUrl}
        alt=""
        aria-hidden="true"
        draggable={false}
      />
    );
  }
  return <>{children ?? "✦"}</>;
}
