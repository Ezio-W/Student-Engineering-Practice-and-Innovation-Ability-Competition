/* dcn-twin/1.0 browser client: WS + auto-reconnect + command channel.
   Zero dependencies, zero CDN -- must work with the venue Wi-Fi switched off. */
(function (global) {
  'use strict';

  const TYPE_COLOR = {
    up: '#2f9e6e', high: '#c9a227', congested: '#c0392b',
    cleaning: '#7d5fb2', down: '#5a5a5a'
  };

  function wsUrl() {
    const proto = location.protocol === 'https:' ? 'wss:' : 'ws:';
    return proto + '//' + location.host + '/ws';
  }

  class TwinClient {
    constructor(opts) {
      this.opts = Object.assign({ onState: null, onHello: null, onAlert: null,
        onFlows: null, onAck: null, onError: null, onStatus: null }, opts || {});
      this.seq = 0;
      this.retry = 0;
      this.link = 'connecting';
      this.connect();
    }

    connect() {
      this.setStatus('connecting');
      let ws;
      try { ws = new WebSocket(wsUrl()); } catch (e) { return this.scheduleRetry(); }
      this.ws = ws;
      ws.onopen = () => {
        this.retry = 0;
        this.setStatus('online');
      };
      ws.onclose = () => { this.setStatus('offline'); this.scheduleRetry(); };
      ws.onerror = () => { this.setStatus('offline'); };
      ws.onmessage = (ev) => {
        let msg;
        try { msg = JSON.parse(ev.data); } catch (e) { return; }
        this.dispatch(msg);
      };
    }

    scheduleRetry() {
      const delay = Math.min(4000, 400 * Math.pow(1.7, this.retry++));
      setTimeout(() => this.connect(), delay);
    }

    dispatch(msg) {
      const d = msg.data || {};
      switch (msg.type) {
        case 'hello': if (this.opts.onHello) this.opts.onHello(d); break;
        case 'state': if (this.opts.onState) this.opts.onState(d); break;
        case 'alert': if (this.opts.onAlert) this.opts.onAlert(d); break;
        case 'flows': if (this.opts.onFlows) this.opts.onFlows(d.flows || []); break;
        case 'ack': if (this.opts.onAck) this.opts.onAck(d); break;
        case 'error': if (this.opts.onError) this.opts.onError(d); break;
        default: break;
      }
    }

    setStatus(s) {
      this.link = s;
      if (this.opts.onStatus) this.opts.onStatus(s);
    }

    send(action, params) {
      if (!this.ws || this.ws.readyState !== 1) {
        if (this.opts.onError) this.opts.onError({ code: 'offline',
          message: '控制端未连接，请检查热点与服务器' });
        return false;
      }
      this.ws.send(JSON.stringify({
        type: 'command', v: 1, ts: Date.now(), seq: ++this.seq,
        data: { action: action, params: params || {} }
      }));
      return true;
    }
  }

  function fmt(v, digits) {
    if (v === null || v === undefined || Number.isNaN(v)) return '--';
    return Number(v).toFixed(digits === undefined ? 1 : digits);
  }

  global.DCN = { TwinClient: TwinClient, TYPE_COLOR: TYPE_COLOR, fmt: fmt };
})(window);