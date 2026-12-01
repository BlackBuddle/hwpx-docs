(function () {
  'use strict';

  var params = new URLSearchParams(window.location.search);
  var isFlat = params.get('flat') === '1';
  var isReduced = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  var skipMotion = isFlat || isReduced;

  /* 1. Accessible 3-Platform Tablist + Sliding Indicator + Copy */
  var tabButtons = Array.prototype.slice.call(document.querySelectorAll('[role="tab"]'));
  var tabPanels = Array.prototype.slice.call(document.querySelectorAll('[role="tabpanel"]'));
  var tabIndicator = document.querySelector('.tab-indicator');
  var copyBtn = document.getElementById('copy-install-btn');
  var copyStatus = document.getElementById('copy-status');
  var activeTabKey = 'claude';

  function positionIndicator(btn) {
    if (!tabIndicator || !btn) return;
    tabIndicator.style.width = btn.offsetWidth + 'px';
    tabIndicator.style.transform = 'translateX(' + btn.offsetLeft + 'px)';
  }

  function activateTab(nextBtn, moveFocus) {
    if (!nextBtn) return;
    activeTabKey = nextBtn.getAttribute('data-tab') || 'claude';
    var targetId = nextBtn.getAttribute('aria-controls');

    tabButtons.forEach(function (btn) {
      var selected = btn === nextBtn;
      btn.setAttribute('aria-selected', selected ? 'true' : 'false');
      btn.setAttribute('tabindex', selected ? '0' : '-1');
    });

    tabPanels.forEach(function (panel) {
      if (panel.id === targetId) {
        panel.removeAttribute('hidden');
      } else {
        panel.setAttribute('hidden', '');
      }
    });

    positionIndicator(nextBtn);
    if (moveFocus) nextBtn.focus();
  }

  if (tabButtons.length > 0) {
    positionIndicator(tabButtons[0]);
    window.addEventListener('resize', function () {
      var current = tabButtons.find(function (b) {
        return b.getAttribute('aria-selected') === 'true';
      });
      positionIndicator(current);
    });

    tabButtons.forEach(function (btn, idx) {
      btn.addEventListener('click', function () {
        activateTab(btn, false);
      });
      btn.addEventListener('keydown', function (e) {
        var nextIdx = null;
        if (e.key === 'ArrowRight') nextIdx = (idx + 1) % tabButtons.length;
        if (e.key === 'ArrowLeft') nextIdx = (idx - 1 + tabButtons.length) % tabButtons.length;
        if (e.key === 'Home') nextIdx = 0;
        if (e.key === 'End') nextIdx = tabButtons.length - 1;
        if (nextIdx !== null) {
          e.preventDefault();
          activateTab(tabButtons[nextIdx], true);
        }
      });
    });
  }

  if (copyBtn) {
    var copyTimer = null;
    copyBtn.addEventListener('click', function () {
      var activePanel = document.getElementById('panel-' + activeTabKey);
      var codeEl = activePanel ? activePanel.querySelector('pre code') : null;
      var text = codeEl ? codeEl.textContent.trim() : '';
      if (!text) return;

      var finish = function (ok) {
        copyBtn.textContent = ok ? '복사됨' : '선택 복사';
        if (copyStatus) {
          copyStatus.textContent = ok ? '설치 명령을 클립보드에 복사했습니다.' : '클립보드 접근이 제한되어 있습니다.';
        }
        window.clearTimeout(copyTimer);
        copyTimer = window.setTimeout(function () {
          copyBtn.textContent = '복사';
        }, 1600);
      };

      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(text).then(function () {
          finish(true);
        }, function () {
          finish(false);
        });
      } else {
        finish(false);
      }
    });
  }

  /* 2. Hero 3-Sheet A4 Document Deck */
  var deckStage = document.getElementById('hero-deck');
  var deckCards = deckStage ? Array.prototype.slice.call(deckStage.querySelectorAll('.deck-card')) : [];
  var deckDots = Array.prototype.slice.call(document.querySelectorAll('.deck-dot'));
  var deckPrev = document.getElementById('deck-prev');
  var deckNext = document.getElementById('deck-next');
  var deckLabel = document.getElementById('deck-current-label');
  var deckCounter = document.getElementById('deck-counter');
  var deckTitles = ['공문 안내문', '개조식 보고서', '프로젝트 계획서'];
  var activeDeckIndex = 0;

  function renderDeck(index) {
    if (deckCards.length === 0) return;
    var n = deckCards.length;
    activeDeckIndex = ((index % n) + n) % n;

    deckCards.forEach(function (card, idx) {
      var pos = (idx - activeDeckIndex + n) % n;
      card.setAttribute('data-pos', String(pos));
      if (pos === 0) {
        card.classList.add('is-active');
      } else {
        card.classList.remove('is-active');
      }
    });

    deckDots.forEach(function (dot, idx) {
      var on = idx === activeDeckIndex;
      dot.classList.toggle('is-active', on);
      dot.setAttribute('aria-pressed', on ? 'true' : 'false');
    });

    if (deckLabel) deckLabel.textContent = deckTitles[activeDeckIndex] || '';
    if (deckCounter) deckCounter.textContent = (activeDeckIndex + 1) + ' / ' + n;
  }

  deckCards.forEach(function (card) {
    card.addEventListener('click', function () {
      var idx = Number(card.getAttribute('data-index') || '0');
      if (idx === activeDeckIndex) {
        renderDeck(activeDeckIndex + 1);
      } else {
        renderDeck(idx);
      }
    });
  });

  deckDots.forEach(function (dot) {
    dot.addEventListener('click', function () {
      renderDeck(Number(dot.getAttribute('data-dot') || '0'));
    });
  });

  if (deckPrev) {
    deckPrev.addEventListener('click', function () {
      renderDeck(activeDeckIndex - 1);
    });
  }

  if (deckNext) {
    deckNext.addEventListener('click', function () {
      renderDeck(activeDeckIndex + 1);
    });
  }

  if (deckStage) {
    deckStage.addEventListener('keydown', function (e) {
      if (e.key === 'ArrowRight') {
        e.preventDefault();
        renderDeck(activeDeckIndex + 1);
      } else if (e.key === 'ArrowLeft') {
        e.preventDefault();
        renderDeck(activeDeckIndex - 1);
      }
    });
  }

  /* 3. One-Shot Scroll Reveal & Telemetry Bars + Numeric Count-Up */
  var revealEls = Array.prototype.slice.call(document.querySelectorAll('[data-reveal]'));
  var barFills = Array.prototype.slice.call(document.querySelectorAll('.bar-fill'));
  var countEls = Array.prototype.slice.call(document.querySelectorAll('[data-count-to]'));
  var telemetryPlayed = false;

  function formatCount(el, val) {
    var decimals = Number(el.getAttribute('data-decimals') || '0');
    var prefix = el.getAttribute('data-prefix') || '';
    var suffix = el.getAttribute('data-suffix') || '';
    var fixed = decimals > 0 ? val.toFixed(decimals) : String(Math.round(val));
    return prefix + fixed + suffix;
  }

  function settleTelemetry(immediate) {
    if (telemetryPlayed) return;
    telemetryPlayed = true;

    barFills.forEach(function (bar) {
      bar.classList.add('is-settled');
    });

    if (immediate) {
      countEls.forEach(function (el) {
        var target = Number(el.getAttribute('data-count-to') || '0');
        el.textContent = formatCount(el, target);
      });
      return;
    }

    var duration = 220;
    var startTime = performance.now();

    function tick(now) {
      var progress = Math.min(1, (now - startTime) / duration);
      var eased = 1 - Math.pow(1 - progress, 3);
      countEls.forEach(function (el) {
        var target = Number(el.getAttribute('data-count-to') || '0');
        el.textContent = formatCount(el, target * eased);
      });
      if (progress < 1) {
        window.requestAnimationFrame(tick);
      }
    }

    window.requestAnimationFrame(tick);
  }

  if (skipMotion) {
    revealEls.forEach(function (el) {
      el.classList.add('is-visible');
    });
    settleTelemetry(true);
  } else {
    revealEls.forEach(function (el, idx) {
      var delay = Math.min(idx % 6, 3) * 20;
      el.style.setProperty('--reveal-delay', delay + 'ms');
    });

    if ('IntersectionObserver' in window) {
      var observer = new IntersectionObserver(function (entries) {
        entries.forEach(function (entry) {
          if (!entry.isIntersecting) return;
          entry.target.classList.add('is-visible');
          if (entry.target.id === 'telemetry' || entry.target.closest('#telemetry')) {
            settleTelemetry(false);
          }
          observer.unobserve(entry.target);
        });
      }, { threshold: 0.06, rootMargin: '0px 0px -20px 0px' });

      revealEls.forEach(function (el) {
        observer.observe(el);
      });
    } else {
      revealEls.forEach(function (el) {
        el.classList.add('is-visible');
      });
      settleTelemetry(true);
    }
  }

  /* 4. Accessible 7-Example Lightbox Modal */
  var modal = document.getElementById('example-modal');
  var modalTitle = document.getElementById('modal-title');
  var modalDesc = document.getElementById('modal-desc');
  var modalImg = document.getElementById('modal-img');
  var modalSource = document.getElementById('modal-source');
  var modalLink = document.getElementById('modal-link');
  var modalCloseBtn = document.getElementById('modal-close-btn');
  var exampleCards = Array.prototype.slice.call(document.querySelectorAll('.example-card'));
  var lastFocusedCard = null;

  function openExampleModal(card) {
    if (!modal || !card) return;
    lastFocusedCard = card;

    var title = card.getAttribute('data-title') || '';
    var desc = card.getAttribute('data-desc') || '';
    var img = card.getAttribute('data-img') || '';
    var source = card.getAttribute('data-source') || '';
    var url = card.getAttribute('data-url') || '#';

    if (modalTitle) modalTitle.textContent = title;
    if (modalDesc) modalDesc.textContent = desc;
    if (modalImg) {
      modalImg.src = img;
      modalImg.alt = title + ' 1쪽';
    }
    if (modalSource) modalSource.textContent = source;
    if (modalLink) modalLink.href = url;

    if (typeof modal.showModal === 'function') {
      if (!modal.open) modal.showModal();
    } else {
      modal.setAttribute('open', '');
    }
    if (modalCloseBtn) modalCloseBtn.focus();
  }

  function closeExampleModal() {
    if (!modal) return;
    if (typeof modal.close === 'function') {
      if (modal.open) modal.close();
    } else {
      modal.removeAttribute('open');
    }
    if (lastFocusedCard && typeof lastFocusedCard.focus === 'function') {
      lastFocusedCard.focus();
      lastFocusedCard = null;
    }
  }

  exampleCards.forEach(function (card) {
    card.addEventListener('click', function () {
      openExampleModal(card);
    });
  });

  if (modalCloseBtn) {
    modalCloseBtn.addEventListener('click', closeExampleModal);
  }

  if (modal) {
    modal.addEventListener('click', function (e) {
      if (e.target === modal) closeExampleModal();
    });
    modal.addEventListener('cancel', function (e) {
      e.preventDefault();
      closeExampleModal();
    });
    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape' && modal.hasAttribute('open')) {
        e.preventDefault();
        closeExampleModal();
      }
    });
  }
})();
