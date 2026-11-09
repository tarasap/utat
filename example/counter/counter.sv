module Counter (
  input clock,
  input reset,
  input enable,
  output reg [7:0] count
);

  always @(posedge clock) begin
    if (reset) begin
      count <= 8'd0;
    end

    else begin
        if (enable) begin
            count <= count + 1;
        end
    end
  end
endmodule