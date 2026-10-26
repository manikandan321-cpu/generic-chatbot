function getLauncherBackground(settings) {
    const start = settings.backgroundColor || "#215cff";
    const end = settings.gradientEndColor || "#6e8dff";
    switch (settings.backgroundMode) {
        case "solid":
            return start;
        case "soft-gradient":
            return `linear-gradient(135deg, ${start}, color-mix(in srgb, ${end} 66%, ${start}))`;
        case "dark-gradient":
            return `linear-gradient(135deg, color-mix(in srgb, ${start} 76%, black), color-mix(in srgb, ${end} 76%, black))`;
        case "radial-gradient":
            return `radial-gradient(circle at 24% 16%, ${end}, ${start} 76%)`;
        case "aurora-gradient":
            return `linear-gradient(125deg, ${start}, ${end}, #115e59)`;
        case "gradient":
        default:
            return `linear-gradient(135deg, ${start}, ${end})`;
    }
}

function AssistantLauncher({ onClick, settings }) {
    const customized = settings?.enabled === true;
    const size = Number(settings?.size) || 58;
    const shape = settings?.shape || "oval";
    const displayMode = settings?.displayMode || "logo-text";
    const entranceAnimation = settings?.entranceAnimation || "none";
    const attentionEffect = settings?.attentionEffect || "none";
    const hoverEffect = settings?.hoverEffect || "none";
    const clickEffect = settings?.clickEffect || "none";
    const position = settings?.position || "bottom-right";
    const horizontalOffset = Number(settings?.horizontalOffset) || 24;
    const verticalOffset = Number(settings?.verticalOffset) || 24;
    const mobileSize = Number(settings?.mobileSize) || 54;
    const compactShapes = new Set([
        "circle", "rounded-square", "soft-square", "rounded-triangle",
        "soft-triangle", "rounded-diamond", "rounded-hexagon",
    ]);
    const compact = compactShapes.has(shape);
    const iconSize = Math.round(size * (settings?.logoUrl ? (compact ? 0.72 : 0.66) : (compact ? 0.44 : 0.62)));
    const width = compact
        ? `${size}px`
        : displayMode === "logo-only"
            ? `${Math.round(size * 1.28)}px`
            : "auto";
    const launcherStyle = customized
        ? {
            "--launcher-height": `${size}px`,
            "--launcher-width": width,
            "--launcher-padding": compact ? "4px" : `0 ${Math.round(size * 0.33)}px 0 ${Math.round(size * 0.22)}px`,
            "--launcher-gap": compact ? "1px" : `${Math.max(7, Math.round(size * 0.155))}px`,
            "--launcher-icon-size": `${iconSize}px`,
            "--launcher-icon-radius": compact ? "50%" : `${Math.round(size * 0.22)}px`,
            "--launcher-font-size": `${settings.fontSize}px`,
            "--launcher-text-color": settings.textColor,
            "--launcher-background": getLauncherBackground(settings),
            "--launcher-horizontal-offset": `${horizontalOffset}px`,
            "--launcher-vertical-offset": `${verticalOffset}px`,
            "--launcher-mobile-size": `${mobileSize}px`,
            "--launcher-effective-size": `${size}px`,
            left: position === "bottom-left" ? `${horizontalOffset}px` : "auto",
            right: position === "bottom-right" ? `${horizontalOffset}px` : "auto",
            bottom: `${verticalOffset}px`,
        }
        : undefined;
    const icons = { sparkles: "✦", chat: "●", bot: "▣", none: "" };
    const label = customized ? settings.label : "Ask AI";
    const auxiliaryStyle = customized ? {
        "--launcher-horizontal-offset": `${horizontalOffset}px`,
        "--launcher-vertical-offset": `${verticalOffset}px`,
        "--launcher-mobile-size": `${mobileSize}px`,
        "--launcher-effective-size": `${size}px`,
        "--launcher-welcome-delay": `${Number(settings.welcomeDelaySeconds) || 0}s`,
    } : undefined;

    return (
        <>
        <button
            type="button"
            className={`ai-launcher ${customized ? `launcher-shape--${shape} launcher-mode--${displayMode} launcher-entrance--${entranceAnimation} launcher-attention--${attentionEffect} launcher-hover--${hoverEffect} launcher-click--${clickEffect}` : ""}`.trim()}
            onClick={onClick}
            aria-label={`Open ${label || "AI"} assistant`}
            style={launcherStyle}
        >
            <span className="launcher-glow"></span>
            {(!customized || displayMode !== "text-only") && (
                <span className={`launcher-star ${customized && settings.logoUrl ? "has-logo" : ""}`}>
                    {customized && settings.logoUrl ? (
                        <img className="launcher-logo" src={settings.logoUrl} alt="" />
                    ) : (
                        customized ? icons[settings.icon] : "✦"
                    )}
                </span>
            )}
            {(!customized || displayMode !== "logo-only") && (
                <span className="launcher-text">{label}</span>
            )}
        </button>
        {customized && settings.welcomeBubbleEnabled && (
            <span className={`ai-launcher-welcome ai-launcher-welcome--${position}`} style={auxiliaryStyle} role="status">
                {settings.welcomeMessage || "Hi! How can I help?"}
            </span>
        )}
        {customized && settings.notificationDotEnabled && (
            <span className={`ai-launcher-notification ai-launcher-notification--${position}`} style={auxiliaryStyle} aria-hidden="true" />
        )}
        </>
    );
}

export default AssistantLauncher;
