const drawer = () => {
  const nav = document.querySelector('.p-nav-full-screen');
  const toggleButton = document.querySelector('.js-toggle-hamburger');
  if (!nav || !toggleButton) return;

  const setNavVisible = (isVisible) => {
    nav.classList.toggle('is-show', isVisible);
    document.body.classList.toggle('is-fixed', isVisible);
    toggleButton.classList.toggle('is-active', isVisible);
  };

  toggleButton.addEventListener('click', () => {
    setNavVisible(!nav.classList.contains('is-show'));
  });

  // メニュー内のリンクも背景も、クリックされたら閉じる
  nav.addEventListener('click', () => setNavVisible(false));

  // リサイズ時にナビゲーションを閉じる
  window.addEventListener('resize', () => setNavVisible(false));
};

export default drawer;
