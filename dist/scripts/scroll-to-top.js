const scrollToTop = () => {
  // トップに戻るバッジを作成して初期化
  const scrollToTopElement = document.createElement('a');
  scrollToTopElement.href = '#';
  scrollToTopElement.classList.add('p-scroll-to-top', 'is-hidden');
  scrollToTopElement.innerHTML = '<span><span>Top</span></span>';
  document.body.appendChild(scrollToTopElement);

  function hideScrollToTop() {
    scrollToTopElement.classList.remove('is-show');
    setTimeout(() => {
      scrollToTopElement.classList.add('is-hidden');
    }, 200);
  }

  function showScrollToTop() {
    scrollToTopElement.classList.add('is-show');
    setTimeout(() => {
      scrollToTopElement.classList.remove('is-hidden');
    }, 200);
  }

  function handleScroll() {
    if (window.scrollY > 310) {
      showScrollToTop();
    } else {
      hideScrollToTop();
    }
  }
  // スクロールイベントを監視して状態を切り替える
  window.addEventListener('scroll', handleScroll);
};

export default scrollToTop;
