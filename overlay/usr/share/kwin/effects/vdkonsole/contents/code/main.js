/*
    Visual Death: Konsole gleitet von oben. Für alle anderen Fenster unverändert der Squash-Effekt von KWin.
    SPDX-FileCopyrightText: 2018 Vlad Zahorodnii <vlad.zahorodnii@kde.org>
    SPDX-License-Identifier: GPL-2.0-or-later
*/
"use strict";

var konsole = {
    dauer: function () { return animationTime(320); },
    passt: function (window) {
        return window.windowClass.indexOf("org.kde.konsole") >= 0 && window.normalWindow;
    },
    // rein: von oben herein, sonst wieder hinauf
    gleite: function (window, rein) {
        if (window.gleiten) {
            cancel(window.gleiten);
        }
        var weg = { value1: 0.0, value2: -(window.geometry.height + 40) };
        var da = { value1: 0.0, value2: 0.0 };
        window.setData(Effect.WindowForceBlurRole, true);
        window.gleiten = animate({
            window: window,
            curve: rein ? QEasingCurve.OutCubic : QEasingCurve.InCubic,
            duration: konsole.dauer(),
            keepAlive: false,
            animations: [{ type: Effect.Translation, from: rein ? weg : da, to: rein ? da : weg }]
        });
    }
};

var squashEffect = {
    duration: animationTime(250),
    loadConfig: function () {
        squashEffect.duration = animationTime(250);
    },
    iconGeometry: function (window) {
        var iconRect = window.iconGeometry;
        if (iconRect.width != 0 && iconRect.height != 0) {
            return iconRect;
        }

        var windowRect = window.geometry;
        return {
            x: windowRect.x + windowRect.width / 2,
            y: windowRect.y + windowRect.height / 2,
            width: 0,
            height: 0
        };
    },
    slotWindowMinimized: function (window) {
        if (effects.hasActiveFullScreenEffect) {
            return;
        }

        if (konsole.passt(window)) {
            konsole.gleite(window, false);
            return;
        }

        window.setData(Effect.WindowForceBlurRole, true);

        var iconRect = squashEffect.iconGeometry(window);

        if (window.unminimizeAnimation) {
            if (redirect(window.unminimizeAnimation, Effect.Backward)) {
                return;
            }
            cancel(window.unminimizeAnimation);
            delete window.unminimizeAnimation;
        }

        if (window.minimizeAnimation) {
            if (redirect(window.minimizeAnimation, Effect.Forward)) {
                return;
            }
            cancel(window.minimizeAnimation);
        }

        var windowRect = window.geometry;

        window.setData(Effect.WindowForceBlurRole, true);

        window.minimizeAnimation = animate({
            window: window,
            curve: QEasingCurve.InCubic,
            duration: squashEffect.duration,
            keepAlive: false,
            animations: [
                {
                    type: Effect.Size,
                    from: {
                        value1: windowRect.width,
                        value2: windowRect.height
                    },
                    to: {
                        value1: iconRect.width,
                        value2: iconRect.height
                    }
                },
                {
                    type: Effect.Translation,
                    from: {
                        value1: 0.0,
                        value2: 0.0
                    },
                    to: {
                        value1: iconRect.x - windowRect.x -
                            (windowRect.width - iconRect.width) / 2,
                        value2: iconRect.y - windowRect.y -
                            (windowRect.height - iconRect.height) / 2,
                    }
                },
                {
                    type: Effect.Opacity,
                    from: 1.0,
                    to: 0.0
                }
            ]
        });
    },
    slotWindowUnminimized: function (window) {
        if (effects.hasActiveFullScreenEffect) {
            return;
        }

        if (konsole.passt(window)) {
            konsole.gleite(window, true);
            return;
        }

        window.setData(Effect.WindowForceBlurRole, true);

        var iconRect = squashEffect.iconGeometry(window);

        if (window.minimizeAnimation) {
            if (redirect(window.minimizeAnimation, Effect.Backward)) {
                return;
            }
            cancel(window.minimizeAnimation);
            delete window.minimizeAnimation;
        }

        if (window.unminimizeAnimation) {
            if (redirect(window.unminimizeAnimation, Effect.Forward)) {
                return;
            }
            cancel(window.unminimizeAnimation);
        }

        var windowRect = window.geometry;

        window.setData(Effect.WindowForceBlurRole, true);

        window.unminimizeAnimation = animate({
            window: window,
            curve: QEasingCurve.OutCubic,
            duration: squashEffect.duration,
            keepAlive: false,
            animations: [
                {
                    type: Effect.Size,
                    from: {
                        value1: iconRect.width,
                        value2: iconRect.height
                    },
                    to: {
                        value1: windowRect.width,
                        value2: windowRect.height
                    }
                },
                {
                    type: Effect.Translation,
                    from: {
                        value1: iconRect.x - windowRect.x -
                            (windowRect.width - iconRect.width) / 2,
                        value2: iconRect.y - windowRect.y -
                            (windowRect.height - iconRect.height) / 2,
                    },
                    to: {
                        value1: 0.0,
                        value2: 0.0
                    }
                },
                {
                    type: Effect.Opacity,
                    from: 0.0,
                    to: 1.0
                }
            ]
        });
    },
    slotWindowAdded: function (window) {
        if (konsole.passt(window) && !effects.hasActiveFullScreenEffect && !window.minimized) {
            effect.grab(window, Effect.WindowAddedGrabRole, true);   // kein zweites Einblenden dazwischen
            konsole.gleite(window, true);
        }
        window.minimizedChanged.connect(() => {
            if (window.minimized) {
                squashEffect.slotWindowMinimized(window);
            } else {
                squashEffect.slotWindowUnminimized(window);
            }
        });
    },
    restoreForceBlurState: function(window) {
        window.setData(Effect.WindowForceBlurRole, null);
    },
    init: function () {
        effect.configChanged.connect(squashEffect.loadConfig);
        effect.animationEnded.connect(this.restoreForceBlurState.bind(this));

        effects.windowAdded.connect(squashEffect.slotWindowAdded);
        for (const window of effects.stackingOrder) {
            window.minimizedChanged.connect(() => {
                if (window.minimized) {
                    squashEffect.slotWindowMinimized(window);
                } else {
                    squashEffect.slotWindowUnminimized(window);
                }
            });
        }
    }
};

squashEffect.init();
