import base64
from io import BytesIO
from pathlib import Path
from subprocess import run
from tempfile import TemporaryDirectory
from alive import HERE, export, studio

import numpy as np
from PIL import Image, ImageDraw


def reference():
    im = Image.new("RGBA", (256, 256))
    brush = ImageDraw.Draw(im)
    for bounds, color in [
        ((89, 12, 166, 65), "#ffa33d"), ((83, 72, 172, 154), "#3280c9"),
        ((48, 75, 76, 151), "#ffa33d"), ((179, 75, 207, 151), "#ffa33d"),
        ((87, 162, 123, 243), "#326080"), ((132, 162, 168, 243), "#326080"),
    ]:
        brush.rounded_rectangle(bounds, radius=6, fill=color)
    brush.rectangle((104,30,151,43), fill="#152a44")
    return im


def measure(tmp):
    src = reference()
    path = tmp / "input.png"
    src.save(path)
    with studio() as (page, version):
        page.evaluate("""() => {
          window.latencies=[];
          for(const [id,event] of [['file','change'],['command','input']]){
            document.getElementById(id).addEventListener(event,()=>{
              if(id==="command" && !["turn 5","turn 0","jump","rest"].includes(document.getElementById(id).value))return;
              const start=performance.now();
              const obs=new MutationObserver(()=>{
                obs.disconnect();
                requestAnimationFrame(()=>requestAnimationFrame(()=>latencies.push(performance.now()-start)));
              });
              obs.observe(document.querySelector('output'),{childList:true,subtree:true});
            },true);
          }
        }""")
        page.locator('#file').set_input_files(path)
        page.wait_for_function('latencies.length===1')
        assert page.locator('output').inner_text().startswith('Walking')
        command = page.locator('#command')
        def pixels():
            return page.evaluate("document.querySelector('canvas').toDataURL()")
        previous = pixels()
        for i, text in enumerate(['turn 5','turn 0','jump','rest']):
            command.fill('')
            command.press_sequentially(text)
            page.wait_for_function(f'latencies.length==={i+2}')
            current = pixels()
            assert current != previous, text
            previous = current
        times = page.evaluate('latencies')

        png = base64.b64decode(page.evaluate("document.querySelector('canvas').toDataURL().split(',')[1]"))
        mask = np.array(Image.open(BytesIO(png)))[:,:,3] > 127
        expected = np.asarray(src)[:,:,3] > 127
        y,x = np.nonzero(mask)
        actual = Image.fromarray(mask[y.min():y.max()+1,x.min():x.max()+1]).resize((160,232))
        expected = expected[12:244,48:208]
        iou = (expected & actual).sum() / (expected | actual).sum()
        print(version, 'upload and edits ms', times, 'front silhouette IoU', iou)
        assert iou >= .95
        dest = tmp / 'export.glb'
        export(page, dest)
        run(['node', HERE / 'check.mjs', dest], check=True)
        page.locator('#file').set_input_files(dict(name="bad.png",mimeType="image/png",buffer=b"invalid"))
        page.wait_for_function("document.querySelector('#save').disabled")
        assert times[0] < 1000 and max(times[1:]) < 100


if __name__ == '__main__':
    with TemporaryDirectory() as tmp:
        measure(Path(tmp))
