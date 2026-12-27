module.exports = async (args) => (await import('./server/launcher.js')).main(args);
