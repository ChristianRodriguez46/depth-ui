// The events Depth UI sends, so editors know their names and what they carry.
// Each event is listed here in the change that first sends it. The entry's
// types import DpEventName from this file, which brings the listing along.
//
// For the table of events on the reference page, each comment ends with
// @sentBy, and with @cancelable when preventDefault() stops what it announces.

import type { RegionState } from './loading.js';
import type { SidebarState } from './sidebar.js';

declare global {
    interface GlobalEventHandlersEventMap {
        /**
         * A data-dp-dismiss button was pressed, sent on the element about to be hidden. preventDefault() keeps it.
         * @sentBy The element about to be hidden
         * @cancelable
         */
        'dp:dismiss': CustomEvent<null>;
        /**
         * A tab's panel was shown, also the first one as tabs start. Sent on that panel, however the tab was chosen.
         * @sentBy The tab's panel
         */
        'dp:select': CustomEvent<null>;
        /**
         * An element you hid is gone: an alert, a chip or anything else closed by a data-dp-dismiss button or dp.hide(). It is hidden and focus has moved on. detail.reason is 'close' after the button and 'code' after dp.hide(). A dialog and a popover have close and toggle, and a message of dp.toast() has onClose. It bubbles, so one from an element inside reaches you too.
         * @sentBy The element that was hidden
         */
        'dp:close': CustomEvent<{ reason: 'close' | 'code' }>;
        /**
         * A loading region or a sidebar changed, and detail.state says to what. From a sidebar it is 'collapsed' or 'open', when the visitor presses its button. From a region it is 'loading', 'ready', 'empty' or 'error': with 'ready' from dp.fill(), detail.count is what its count gave, and with 'error' from dp.fill(), detail.error is what was thrown. dp.showState() sends it only when the state changes, and dp.fill() sends each of its own. It bubbles and can sit inside another, so check event.target.
         * @sentBy The loading region, or the sidebar
         */
        'dp:state': CustomEvent<{ state: RegionState | SidebarState; count?: number; error?: unknown }>;
    }

    // an element found by a selector is only an Element, so it is told too
    interface ElementEventMap extends Pick<GlobalEventHandlersEventMap, 'dp:dismiss' | 'dp:select' | 'dp:close' | 'dp:state'> {}

    interface DocumentEventMap {
        /**
         * A setting changed: theme, look, version or another. Read the new values with dp.settings.get().
         * @sentBy document
         */
        'dp:settings': CustomEvent<null>;
    }
}

/** The names of the events Depth UI sends, on an element or on document. */
export type DpEventName = 'dp:settings' | 'dp:dismiss' | 'dp:select' | 'dp:close' | 'dp:state';
