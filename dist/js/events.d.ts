// The events Depth UI sends, so editors know their names and what they carry.
// Each event is listed here in the change that first sends it. The entry's
// types import DpEventName from this file, which brings the listing along.

declare global {
    interface GlobalEventHandlersEventMap {
        /** A data-dp-dismiss button was pressed, sent on the element about to be hidden. preventDefault() keeps it. */
        'dp:dismiss': CustomEvent<null>;
    }

    interface DocumentEventMap {
        /** A setting changed: theme, look, version or another. Read the new values with dp.settings.get(). */
        'dp:settings': CustomEvent<null>;
    }
}

/** The events Depth UI sends on document. */
export type DpEventName = 'dp:settings' | 'dp:dismiss';
