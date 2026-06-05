using Emgu.CV;
using Emgu.CV.Structure;
using PlotDigitizer.Core;
using System;
using System.Collections.Generic;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Text.Json;

namespace PlotDigitizer.Automation;

internal static class Program
{
    private static int Main(string[] args)
    {
        try
        {
            var requestPath = GetArg(args, "--request");
            var outputPath = GetArg(args, "--output");
            if (requestPath is null || outputPath is null)
            {
                Console.Error.WriteLine("Usage: PlotDigitizer.Automation --request request.json --output series.json");
                return 2;
            }

            var request = JsonSerializer.Deserialize<AutomationRequest>(
                File.ReadAllText(requestPath),
                new JsonSerializerOptions { PropertyNameCaseInsensitive = true });
            if (request is null || string.IsNullOrWhiteSpace(request.ImagePath))
            {
                Console.Error.WriteLine("Request JSON must include imagePath.");
                return 2;
            }

            var result = Run(request);
            Directory.CreateDirectory(Path.GetDirectoryName(Path.GetFullPath(outputPath))!);
            File.WriteAllText(outputPath, JsonSerializer.Serialize(result, new JsonSerializerOptions { WriteIndented = true }));
            return 0;
        }
        catch (Exception ex)
        {
            Console.Error.WriteLine(ex.ToString());
            return 1;
        }
    }

    private static AutomationResult Run(AutomationRequest request)
    {
        var service = new EmguCvService();
        using var image = new Image<Rgba, byte>(request.ImagePath);
        var axisLocation = request.AxisLocation?.ToRectangleD() ?? service.GetAxisLocation(image);

        var axisLimit = request.AxisLimit?.ToRectangleD();
        var axisLogBase = request.AxisLogBase?.ToPointD() ?? new PointD(0, 0);
        var result = new AutomationResult
        {
            ImagePath = request.ImagePath,
            ImageWidth = image.Width,
            ImageHeight = image.Height,
            AxisLocation = RectDto.From(axisLocation),
            AxisLimit = axisLimit is null ? null : RectDto.From(axisLimit.Value),
            AxisLogBase = PointDto.From(axisLogBase),
        };

        if (axisLimit is null)
        {
            result.ReviewItems.Add("AxisLimit was not supplied; harness only detected AxisLocation.");
            return result;
        }

        using var cropped = service.CropImage(image, axisLocation);
        foreach (var series in request.Series)
        {
            using var filtered = service.FilterRGB(cropped, series.FilterMin.ToRgba(), series.FilterMax.ToRgba());
            IEnumerable<PointD> pixelPoints = series.DataType.Equals("discrete", StringComparison.OrdinalIgnoreCase)
                ? service.GetDiscretePoints(filtered)
                : service.GetContinuousPoints(filtered);
            var data = service.TransformData(pixelPoints, filtered.Size, axisLimit.Value, axisLogBase).ToList();
            var pixels = pixelPoints.ToList();
            var outputSeries = new SeriesResult
            {
                Label = string.IsNullOrWhiteSpace(series.Label) ? $"series_{result.Series.Count + 1}" : series.Label,
                DataType = series.DataType,
                Rgb = series.Rgb,
            };
            for (var i = 0; i < Math.Min(data.Count, pixels.Count); i++)
            {
                outputSeries.Points.Add(new DataPointDto
                {
                    X = data[i].X,
                    Y = data[i].Y,
                    PixelX = pixels[i].X + axisLocation.Left,
                    PixelY = pixels[i].Y + axisLocation.Top,
                });
            }
            result.Series.Add(outputSeries);
        }

        return result;
    }

    private static string? GetArg(string[] args, string name)
    {
        for (var i = 0; i < args.Length - 1; i++)
        {
            if (args[i].Equals(name, StringComparison.OrdinalIgnoreCase))
            {
                return args[i + 1];
            }
        }
        return null;
    }
}

internal sealed class AutomationRequest
{
    public string ImagePath { get; set; } = "";
    public RectDto? AxisLocation { get; set; }
    public RectDto? AxisLimit { get; set; }
    public PointDto? AxisLogBase { get; set; }
    public List<SeriesRequest> Series { get; set; } = [];
}

internal sealed class SeriesRequest
{
    public string Label { get; set; } = "";
    public string DataType { get; set; } = "continuous";
    public int[] Rgb { get; set; } = [0, 0, 0];
    public RgbaDto FilterMin { get; set; } = new();
    public RgbaDto FilterMax { get; set; } = new() { Red = 255, Green = 255, Blue = 255, Alpha = 255 };
}

internal sealed class AutomationResult
{
    public string ImagePath { get; set; } = "";
    public int ImageWidth { get; set; }
    public int ImageHeight { get; set; }
    public RectDto? AxisLocation { get; set; }
    public RectDto? AxisLimit { get; set; }
    public PointDto AxisLogBase { get; set; } = new();
    public List<string> ReviewItems { get; set; } = [];
    public List<SeriesResult> Series { get; set; } = [];
}

internal sealed class SeriesResult
{
    public string Label { get; set; } = "";
    public string DataType { get; set; } = "continuous";
    public int[] Rgb { get; set; } = [0, 0, 0];
    public List<DataPointDto> Points { get; set; } = [];
}

internal sealed class DataPointDto
{
    public double X { get; set; }
    public double Y { get; set; }
    public double PixelX { get; set; }
    public double PixelY { get; set; }
}

internal struct RectDto
{
    public double Left { get; set; }
    public double Top { get; set; }
    public double Width { get; set; }
    public double Height { get; set; }

    public RectangleD ToRectangleD() => new(Left, Top, Width, Height);
    public static RectDto From(RectangleD r) => new() { Left = r.Left, Top = r.Top, Width = r.Width, Height = r.Height };
}

internal struct PointDto
{
    public double X { get; set; }
    public double Y { get; set; }

    public PointD ToPointD() => new(X, Y);
    public static PointDto From(PointD p) => new() { X = p.X, Y = p.Y };
}

internal sealed class RgbaDto
{
    public double Red { get; set; }
    public double Green { get; set; }
    public double Blue { get; set; }
    public double Alpha { get; set; } = 255;

    public Rgba ToRgba() => new(Red, Green, Blue, Alpha);
}
