import { CanvasTexture, SRGBColorSpace } from 'three';

type PhotoPixels = {
  pixels: Uint8ClampedArray;
  width: number;
  height: number;
  centerX: number;
  centerY: number;
};

const TAU = Math.PI * 2;
const SAMPLE_CENTERS = [
  [0.5, 0.51],
  [0.52, 0.53],
] as const;
const BLOOM_PHOTO_INDEX = [0, 1, 0] as const;

function readPhoto(image: HTMLImageElement, center: readonly [number, number]): PhotoPixels {
  const canvas = document.createElement('canvas');
  canvas.width = image.naturalWidth;
  canvas.height = image.naturalHeight;
  const context = canvas.getContext('2d', { willReadFrequently: true });

  if (!context) throw new Error('Photo texture extraction requires Canvas 2D support.');
  context.drawImage(image, 0, 0);

  return {
    pixels: context.getImageData(0, 0, canvas.width, canvas.height).data,
    width: canvas.width,
    height: canvas.height,
    centerX: canvas.width * center[0],
    centerY: canvas.height * center[1],
  };
}

function isPetalPixel(red: number, green: number, blue: number): boolean {
  const pink = red > green * 1.08 && blue > green * 1.02 && red > 72;
  const pale = red > 208 && green > 165 && blue > 153 && red - green < 105;
  const warm = red > 174 && green > 105 && blue > 62 && red - green > 22;
  const darkPink = red > 20 && red > green * 1.2 && blue > green * 1.1 && red < 155;
  return pink || pale || warm || darkPink;
}

function createPetalTexture(photo: PhotoPixels, angle: number, anisotropy: number): CanvasTexture {
  const canvas = document.createElement('canvas');
  canvas.width = 384;
  canvas.height = 192;
  const context = canvas.getContext('2d');

  if (!context) throw new Error('Photo texture generation requires Canvas 2D support.');

  const texturePixels = context.createImageData(canvas.width, canvas.height);
  const sourceRadius = Math.min(photo.width, photo.height) * 0.45;

  for (let y = 0; y < canvas.height; y += 1) {
    const across = 1 - (y / (canvas.height - 1)) * 2;
    for (let x = 0; x < canvas.width; x += 1) {
      const progress = x / (canvas.width - 1);
      const edge = Math.pow(Math.sin(Math.PI * progress), 0.72);
      const radius = progress * sourceRadius;
      const side = across * edge * sourceRadius * 0.31;
      const sourceX = Math.round(photo.centerX + Math.cos(angle) * radius - Math.sin(angle) * side);
      const sourceY = Math.round(photo.centerY + Math.sin(angle) * radius + Math.cos(angle) * side);
      const insideImage = sourceX >= 0 && sourceX < photo.width && sourceY >= 0 && sourceY < photo.height;
      const sourceIndex = (sourceY * photo.width + sourceX) * 4;
      const red = insideImage ? photo.pixels[sourceIndex] : 0;
      const green = insideImage ? photo.pixels[sourceIndex + 1] : 0;
      const blue = insideImage ? photo.pixels[sourceIndex + 2] : 0;
      const photoDetail = progress > 0.12 && isPetalPixel(red, green, blue);
      const edgeLight = Math.pow(Math.abs(across), 2.4);
      const throat = Math.max(0, 1 - progress * 5.3) * Math.max(0, 1 - Math.abs(across) * 0.72);

      let baseRed = 208 + edgeLight * 43 - throat * 67;
      let baseGreen = 35 + edgeLight * 142 + throat * 129;
      let baseBlue = 86 + edgeLight * 127 + throat * 32;

      const photoMix = photoDetail ? 0.94 : 0;
      const pixel = (y * canvas.width + x) * 4;
      texturePixels.data[pixel] = Math.round(baseRed * (1 - photoMix) + red * photoMix);
      texturePixels.data[pixel + 1] = Math.round(baseGreen * (1 - photoMix) + green * photoMix);
      texturePixels.data[pixel + 2] = Math.round(baseBlue * (1 - photoMix) + blue * photoMix);
      texturePixels.data[pixel + 3] = 255;
    }
  }

  context.putImageData(texturePixels, 0, 0);
  const texture = new CanvasTexture(canvas);
  texture.colorSpace = SRGBColorSpace;
  texture.anisotropy = anisotropy;
  return texture;
}

export function createPhotoPetalTextures(
  images: HTMLImageElement[],
  petalsPerBloom: number,
  anisotropy: number,
): CanvasTexture[][] {
  if (images.length < 3) throw new Error('Three lily reference photographs are required.');

  return BLOOM_PHOTO_INDEX.map((photoIndex, bloomIndex) => {
    const photo = readPhoto(images[photoIndex], SAMPLE_CENTERS[photoIndex]);
    return Array.from({ length: petalsPerBloom }, (_, petalIndex) => {
      const angle = -Math.PI / 2 + (TAU * petalIndex) / petalsPerBloom + bloomIndex * 0.11;
      return createPetalTexture(photo, angle, anisotropy);
    });
  });
}
