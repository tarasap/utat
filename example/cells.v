`timescale 1ns/1ns

module BUF(input A, output Y);
	wire A_pin;
	buf (A_pin, A);
	assign #3 Y = A_pin;
endmodule

module NOT(input A, output Y);
	wire A_pin;
	buf (A_pin, A);
	assign #3 Y = ~A_pin;
endmodule

module NAND(input A, input B, output Y);
	wire A_pin, B_pin;
	buf (A_pin, A);
	buf (B_pin, B);
	assign #5 Y = ~(A_pin & B_pin);
endmodule

module NOR(input A, input B, output Y);
	wire A_pin, B_pin;
	buf (A_pin, A);
	buf (B_pin, B);
	assign #5 Y = ~(A_pin | B_pin);
endmodule

module DFF(input C, input D, output reg Q);
	wire D_pin;
	buf (D_pin, D);
	always @(posedge C)
		Q <= D_pin;
endmodule

module DFF_PP0(input D, input C, input R, output reg Q);
	wire D_pin;
	buf (D_pin, D);
	always @(posedge C or posedge R) begin
		if (R == 1)
			Q <= 0;
		else
			Q <= D_pin;
	end
endmodule

module DFF_PP1(input D, input C, input R, output reg Q);
	wire D_pin;
	buf (D_pin, D);
	always @(posedge C or posedge R) begin
		if (R == 1)
			Q <= 1;
		else
			Q <= D_pin;
	end
endmodule
