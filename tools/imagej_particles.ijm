// Classical ImageJ particle analysis, run headless by tools/benchmark_imagej.py:
//
//   java -Djava.awt.headless=true -jar ij.jar -batch tools/imagej_particles.ijm \
//     "list=/tmp/fields.tsv log=/tmp/times.tsv method=Otsu sigma=0 rolling=0 fill=1 watershed=1 min=40"
//
// list   tab-separated lines: input image, polarity (dark, bright or auto), output TIFF
// log    tab-separated lines written here: input, polarity used, threshold, particles,
//        milliseconds to open, to process (8-bit ... Analyze Particles) and to save
// Every field of a data set gets the same parameters. No plugins: plain ImageJ 1.x commands only.
//
// Steps per field, in menu order:
//   Image > Type > 8-bit
//   Process > Filters > Gaussian Blur...            (only when sigma > 0)
//   Process > Subtract Background...                (only when rolling > 0; "light" when particles are dark)
//   Image > Adjust > Threshold... (method, "Dark background" ticked when particles are bright), Apply
//   Process > Binary > Fill Holes                   (unless fill=0)
//   Process > Binary > Watershed                    (unless watershed=0)
//   Analyze > Analyze Particles... size=min-Infinity, pixel units, Show: Count Masks
//   File > Save As > Tiff... (the 16-bit count mask: pixel value = particle number, 0 = background)
// Particles touching the image edge are kept ("Exclude on edges" is off) and holes were already filled.

function option(text, key, fallback) {
    parts = split(text, " ");
    for (i = 0; i < parts.length; i++)
        if (startsWith(parts[i], key + "="))
            return substring(parts[i], lengthOf(key) + 1);
    return fallback;
}

arg = getArgument();
listing = option(arg, "list", "");
times = option(arg, "log", "");
method = option(arg, "method", "Otsu");
sigma = parseFloat(option(arg, "sigma", "0"));
rolling = parseFloat(option(arg, "rolling", "0"));
holes = parseInt(option(arg, "fill", "1"));
watershed = parseInt(option(arg, "watershed", "1"));
minimum = parseInt(option(arg, "min", "40"));
if (listing == "" || times == "")
    exit("imagej_particles.ijm needs list=<file> and log=<file>");

setBatchMode(true);
setOption("BlackBackground", true);  // masks are 255 on 0 with a normal lookup table
File.saveString("", times);
lines = split(File.openAsString(listing), "\n");
for (n = 0; n < lines.length; n++) {
    field = split(lines[n], "\t");
    if (field.length < 3)
        continue;
    t0 = getTime();
    open(field[0]);
    t1 = getTime();
    run("8-bit");
    pol = field[1];
    if (pol == "auto") {
        // Particles are the minority side of an Otsu cut of the unprocessed image.
        setAutoThreshold("Otsu");
        getThreshold(lower, upper);
        resetThreshold();
        getHistogram(values, counts, 256);
        below = 0;
        for (i = 0; i <= upper; i++)
            below += counts[i];
        if (below <= getWidth() * getHeight() / 2) pol = "dark"; else pol = "bright";
    }
    if (sigma > 0)
        run("Gaussian Blur...", "sigma=" + sigma);
    if (rolling > 0) {
        if (pol == "dark")
            run("Subtract Background...", "rolling=" + rolling + " light");
        else
            run("Subtract Background...", "rolling=" + rolling);
    }
    if (pol == "dark")
        setAutoThreshold(method);
    else
        setAutoThreshold(method + " dark");
    getThreshold(lower, upper);
    if (pol == "dark") cutoff = upper; else cutoff = lower;
    run("Convert to Mask");
    if (holes)
        run("Fill Holes");
    if (watershed)
        run("Watershed");
    mask = getImageID();
    run("Analyze Particles...", "size=" + minimum + "-Infinity pixel show=[Count Masks] clear");
    if (getImageID() == mask)
        exit("Analyze Particles did not return a count mask for " + field[0]);
    getStatistics(area, mean, least, most);
    t2 = getTime();
    saveAs("Tiff", field[2]);
    t3 = getTime();
    File.append(field[0] + "\t" + pol + "\t" + cutoff + "\t" + most + "\t" + (t1 - t0) + "\t" + (t2 - t1) + "\t" + (t3 - t2), times);
    close("*");
}
