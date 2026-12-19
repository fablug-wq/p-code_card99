// Like APEDSK99 (its GAL maps the DSR RAM at >4000->5FFF whatever the CRU):
// the disk controller's DSR answers at every CRU base, always on.
module.exports = function attach(ti, options) {
    const mem = ti.getMemory();
    let card = null;
    const patch = () => {
        if (card) return;
        card = mem.peripheralCards.find(c => c.getDSR && c.getCruAddress && c.getCruAddress() === 0x1100);
        if (card) card.isEnabled = () => true;
    };
    patch();
    return {command: () => { patch(); return {patched: !!card}; }};
};
