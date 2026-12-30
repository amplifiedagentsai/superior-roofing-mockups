(function () {
  'use strict';
  var id = 'd06bf742-d3b7-11f1-a856-9a98a11ff75b';
  var selector = 'iframe[data-webchat-frame][data-widget-id="' + id + '"]';
  var styleId = 'superior-roofing-chat-brand';
  var css =
    'webchat-box{' +
    '--primary-color:#C11D42!important;' +
    '--text-color:#FFFFFF!important;' +
    '--custom-chat-bubble-color:#C11D42!important;' +
    '--custom-chat-button-color:#C11D42!important;' +
    '--custom-chat-bubble-text-color:#FFFFFF!important;' +
    '--custom-chat-button-text-color:#FFFFFF!important;}' +
    'webchat-button button[aria-label="Toggle web chat widget"]{' +
'@media (hover:hover){webchat-button button[aria-label="Toggle web chat widget"]:hover{background-color:#9F1536!important;}}';
    'webchat-button button[aria-label="Toggle web chat widget"]:hover{background-color:#9F1536!important;}';

  function apply(frame) {
    try {
      var doc = frame.contentDocument;
      if (!doc || doc.URL !== 'about:srcdoc' || !doc.head || !doc.body || !doc.querySelector('webchat-root')) return;
      if (!doc.getElementById(styleId)) {
        var style = doc.createElement('style');
        style.id = styleId;
        style.textContent = css;
        doc.head.appendChild(style);
      }
      if (!frame.__srChatObservers) frame.__srChatObservers = new WeakSet();
      if (!frame.__srChatObservers.has(doc)) {
        frame.__srChatObservers.add(doc);
        var pending = false;
        var observer = new MutationObserver(function () {
          if (pending) return;
          pending = true;
          requestAnimationFrame(function () {
            pending = false;
            try {
              if (!doc.getElementById(styleId)) apply(frame);
            } catch (e) {}
          });
        });
        observer.observe(doc.head, {childList:true});
        observer.observe(doc.body, {childList:true, subtree:true, attributes:true, attributeFilter:['src']});
      }
    } catch (e) {
      // Leave the original widget unchanged if the frame is inaccessible.
    }
  }

  function scan() {
    var frames = document.querySelectorAll(selector);
    for (var i = 0; i < frames.length; i++) {
      var frame = frames[i];
      if (!frame.__srChatBound) {
        frame.__srChatBound = true;
        (function (f) {
          f.addEventListener('load', function () { apply(f); });
        })(frame);
      }
      apply(frame);
    }
  }

  function start() {
    scan();
    new MutationObserver(function (records) {
      for (var i = 0; i < records.length; i++) {
        var added = records[i].addedNodes;
        for (var j = 0; j < added.length; j++) {
          var n = added[j];
          if (n.nodeType === 1 && (n.matches(selector) || (n.firstElementChild && n.querySelector(selector)))) {
            scan();
            return;
          }
        }
      }
    }).observe(document.documentElement, {childList:true, subtree:true});
  }

  window.addEventListener('message', function (event) {
    if (event.data && typeof event.data.type === 'string' && event.data.type.indexOf('webchat:') === 0) scan();
  });
  window.addEventListener('pageshow', scan);
  if (document.documentElement) start();
  else document.addEventListener('DOMContentLoaded', start);
})();
