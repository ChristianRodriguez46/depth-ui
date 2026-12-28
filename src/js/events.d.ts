// The events Depth UI sends, so editors know their names and what they carry.
// Each event is listed here in the change that first sends it. The entry's
// types import DpEventName from this file, which brings the listing along.

declare global {
    interface GlobalEventHandlersEventMap {
        /** A data-dp-dismiss button was pressed, sent on the element about to be hidden. preventDefault() keeps it. */
        'dp:dismiss': CustomEvent<null>;
        /** A tab's panel was shown, also the first one as tabs start. Sent on that panel, however the tab was chosen. */
        'dp:select': CustomEvent<null>;
    }

    interface DocumentEventMap {
        /** A setting changed: theme, look, version or another. Read the new values with dp.settings.get(). */
        'dp:settings': CustomEvent<null>;
    }
}

/** The events Depth UI sends on document. */
export type DpEventName = 'dp:settings' | 'dp:dismiss' | 'dp:select';
