import fs from 'node:fs';
const target=process.argv[2];if(!['cloud','emulator'].includes(target)||!fs.existsSync('dist/index.html'))throw Error('Invalid build.');fs.writeFileSync('dist/.kgv-target',target+'\n');
