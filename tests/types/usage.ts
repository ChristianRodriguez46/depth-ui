// Compiled with tsc --noEmit as part of npm run check, never run. It imports the
// package by name, as a TypeScript project does, so a change to the JSDoc that
// breaks users' types fails the check.
import 'depth-ui/css';
import 'depth-ui/rendered.css';
import * as dp from 'depth-ui';
import type { Choices, Setting } from 'depth-ui';

dp.start({ panel: { versions: true } });
dp.start({ panel: { controls: ['look', 'text', 'version'] } });
const listed = ['look', 'text'] as const;
dp.start({ panel: { controls: listed } });
// @ts-expect-error: the panel has no control with this name
dp.start({ panel: { controls: ['size'] } });
dp.setToastTime((message) => 4000 + message.length * 80);
dp.setToastTime(null);
dp.toast('Saved', { timed: 8000 });
// @ts-expect-error: a time is a number, not text
dp.toast('Saved', { timed: '8000' });
dp.settings.set({ theme: 'ocean', look: 'dark' });
// @ts-expect-error: not a look Depth UI has
dp.settings.set({ look: 'dim' });

const saved: Choices = { version: 'rendered', text: '130' };
const name: Setting = 'contrast';
dp.settings.set(saved);
const value: string = dp.settings.get(name);

document.addEventListener('dp:settings', (event) => {
    const changed: CustomEvent<null> = event;
    dp.announce(changed.type + value);
});

dp.fill(document.body, { source: async () => 1, keep: true });
// @ts-expect-error: keep is true or false
dp.fill(document.body, { source: async () => 1, keep: 'yes' });

// fill() passes the source's data on to render and isEmpty
dp.fill(document.body, {
    name: 'the menu',
    source: async () => [{ title: 'Latte' }],
    isEmpty: (items) => items.length === 0,
    render: (items) => items.map((item) => item.title).join(', ')
});

// The words after sending are text, or a function of the server's answer
declare const orderForm: HTMLFormElement;
dp.enhanceForm(orderForm, { send: async () => {}, sent: 'Thanks.', failed: 'Try again.' });
dp.enhanceForm(orderForm, {
    send: async () => ({ number: 1042 }),
    sent: (answer, data) => (data.get('do') === 'draft' ? 'Draft saved.' : `Order ${answer.number} received.`),
    failed: (error) => error.cause?.message
});
dp.enhanceForm(orderForm, {
    send: async () => ({ number: 1042 }),
    // @ts-expect-error: the answer has no such field
    sent: (answer) => answer.total
});

// A server's message for each field: text, or a list whose first text shows
dp.enhanceForm(orderForm, { send: async () => {}, fieldErrors: (error) => error.cause?.errors });
dp.enhanceForm(orderForm, { send: async () => {}, fieldErrors: () => ({ quantity: 'Order 1 to 6 at a time.', name: ['Taken.'] }) });
dp.enhanceForm(orderForm, { send: async () => {}, fieldErrors: () => null });
// An interface names the fields, and has no index signature
interface OrderErrors {
    quantity?: string;
    name?: string[];
}
declare const readOrderErrors: (error: unknown) => OrderErrors | undefined;
dp.enhanceForm(orderForm, { send: async () => {}, fieldErrors: readOrderErrors });
// @ts-expect-error: a message is text, not a number
dp.enhanceForm(orderForm, { send: async () => {}, fieldErrors: () => ({ quantity: 6 }) });

// onClose gets one of the reasons by name
dp.toast('Order removed', { onClose: (reason: dp.CloseReason) => reason !== 'action' });
dp.toast('Uploading', { id: 'upload' });
dp.toast('Order removed', { id: 1042 });
// @ts-expect-error: an id is text or a number
dp.toast('Order removed', { id: {} });
// @ts-expect-error: not a reason a message closes for
dp.toast('Saved', { onClose: (reason) => reason === 'gone' });

// an element found by a selector knows the events too
document.querySelector('#orders')?.addEventListener('dp:state', (event) => {
    const state: dp.RegionState | dp.SidebarState = event.detail.state;
    const count: number | undefined = event.detail.count;
    console.log(state, count);
});
document.querySelector('#notice')?.addEventListener('dp:close', (event) => {
    const reason: 'close' | 'code' = event.detail.reason;
    console.log(reason);
});

// Every word is suggested with what its function gets
dp.setWords({
    close: 'Cerrar',
    wrong: (control) => (control.type === 'email' ? 'Escribe un correo.' : 'Revisa esta respuesta.'),
    charactersLeft: (count) => `Quedan ${count.toFixed(0)} caracteres`,
    loading: (name) => `Cargando ${name.trim()}`,
    on: 'Sí',
    panel: { title: 'Accesibilidad y colores', device: (setting) => (setting === 'look' ? 'Como mi aparato' : 'Como mi dispositivo') }
});
dp.setWords(null);
// @ts-expect-error there is no such word
dp.setWords({ clsoe: 'Cerrar' });
// @ts-expect-error CSS writes this one, so it is text only
dp.setWords({ off: () => 'No' });
