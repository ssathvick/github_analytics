const esbuild = require('esbuild');

process.chdir(__dirname);
esbuild.buildSync({
  bundle: true,
  entryPoints: ['src/dashboard.jsx'],
  outfile: 'dist/dashboard.js',
  minify: true,
  target: ['es2020'],
  define: {'process.env.NODE_ENV': '"production"'},
});
