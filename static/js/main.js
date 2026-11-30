document.addEventListener('DOMContentLoaded', () => {
  const menuButton = document.querySelector('.mobile-menu');
  const navigation = document.querySelector('.nav');

  if (menuButton && navigation) {
    const setMenu = (open) => {
      navigation.classList.toggle('open', open);
      menuButton.setAttribute('aria-expanded', String(open));
    };

    menuButton.setAttribute('aria-controls', 'primary-navigation');
    menuButton.setAttribute('aria-expanded', 'false');
    navigation.id = 'primary-navigation';
    menuButton.addEventListener('click', () => setMenu(!navigation.classList.contains('open')));
    navigation.querySelectorAll('a').forEach((link) => link.addEventListener('click', () => setMenu(false)));
    document.addEventListener('keydown', (event) => {
      if (event.key === 'Escape') setMenu(false);
    });
  }

  document.querySelectorAll('img').forEach((image) => {
    image.addEventListener('load', () => image.classList.add('is-loaded'));
  });
});
