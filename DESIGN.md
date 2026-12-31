# Your own look for Igris

In Igris, open **Settings** and press **Open the design folder**. Everything in that folder is yours, and updates never change it. After a change, press **Show my changes**.

## A new face

Put a picture in the folder and name it `face.png`. These also work: `face.svg`, `face.webp`, `face.jpg`, `face.gif`. A picture with a see-through background looks best, about 900 pixels wide and 1000 high. While he rests, the picture gets dark.

To make the eyes glow, sleep and pulse as they do now, use `face.svg` and put `class="eyes"` on the eyes.

To go back to the first face, take your picture out of the folder.

## New colours and letters

Write in `my.css`. For example:

```css
:root {
  --side: #1c1440;   /* the big field behind his face */
  --bg: #0f1115;     /* the main background */
  --card: #181b21;   /* boxes */
  --ink: #eef0f4;    /* text */
  --mut: #a4adbb;    /* quiet text */
  --red: #7a5cff;    /* buttons and marks */
}
[data-mood="resting"] aside { background: #0d0a20; }   /* while he rests */
h1 { font-family: Georgia, serif; }
```

You can use your own pictures and letters from the same folder, for example `aside { background-image: url(castle.png); background-size: cover; }`.

If something looks broken, empty `my.css` and press **Show my changes**.
