/* One hidden line that screen readers read out. Everything in the library that
   has news uses it, so messages never talk over each other. */
let line = null;

export function startStatus() {
    if (line?.isConnected) {
        return;
    }
    line = document.createElement('div');
    line.className = 'dp-hidden';
    line.id = 'dp-status';
    line.setAttribute('role', 'status');
    document.body.append(line);
}

export function say(message) {
    startStatus();
    line.textContent = message;
}
