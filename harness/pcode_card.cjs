// Reference: the real P-Code card (js99er's PCodeCard) as an external card.
// options.ts: path of js99er's p-code-card.ts (loaded through ts-node).
module.exports = function attach(ti, options) {
    const {PCodeCard} = require(options.ts);
    const card = new PCodeCard();
    ti.getMemory().registerPeripheralCard(card);
    return {command: () => ({enabled: card.isEnabled()})};
};
