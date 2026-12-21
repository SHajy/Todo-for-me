T.currentTheme = () => document.documentElement.dataset.theme
  || (matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light');
T.setTheme = mode => {
  document.documentElement.dataset.theme = mode;
  document.cookie = 'theme=' + mode + ';path=/;max-age=31536000;samesite=lax';
  const meta = T.$('meta[name="theme-color"]');
  if (meta) meta.content = mode === 'dark' ? '#0a0c13' : '#4f46e5';
  T.announce(T.t(mode === 'dark' ? 'theme_dark' : 'theme_light'));
};
T.toggleTheme = () => T.setTheme(T.currentTheme() === 'dark' ? 'light' : 'dark');
